#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Araştırma ajanlarının teklif dosyalarını (W/offers/*.json) tek offers.json'da birleştir ve normalize et.

Ajan dosyası biçimi (references/price-research.md):
  {"line_id": "L01",
   "searched": ["web: 'esp32 devkit fiyat'", "akakce.com", "robotistan.com arama", ...],
   "offers": [{"store": "Robotistan", "url": "https://www.robotistan.com/...", "seller": null,
               "title": "...", "price": 537.27, "vat_included": true, "currency": "TRY",
               "pack_qty": 1, "in_stock": true, "stock_qty": 163,
               "match": "exact|equivalent|caveat", "reason": "...",
               "seen_via": "chrome|web_fetch|search_snippet", "verified": true, "checked_at": "2026-11-25"}],
   "stores": [{"url": "https://www.robotistan.com", "name": "Robotistan", "free_ship_threshold": 1500,
               "shipping_fee": 149, "source": "sepet sayfası"}],
   "notes": "..."}

Yapılanlar:
  * Mağaza kimliği = alan adı (pazaryerinde satıcı varsa 'alanadi:satici').
  * KDV hariç fiyatlar 1,20 ile çarpılır; USD/EUR fiyatlar TCMB kuruyla (veya --fx) TL'ye çevrilir.
  * pack_qty verilmemişse başlıktan tahmin edilir ('10'lu paket' evet, '40'lı header' hayır).
  * Yalnızca arama sonucu özetinden görülen fiyatlar (seen_via=search_snippet) elenir: fiyat sayfada okunmalı.
  * Mağaza eşik/kargo bilgisi: ajanın bulduğu > assets/known_stores.yaml > bilinmiyor (optimizer varsayar).
  * --update-known: ajanların öğrendiği yeni mağaza ve eşik/ücret bilgilerini known_stores.yaml'a ekler.

Örnek: python scripts/merge_offers.py --bom W/bom.json --offers-dir W/offers --out W/offers.json
Çıkış kodu: 0 = tamam, 1 = doğrulama hatası (stdout'ta liste), 2 = kullanım hatası
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from bomlib import (KNOWN_STORES_FILE, emit, load_known_stores, log, parse_pack_qty, parse_tr_number,
                    read_json, store_id_from_url, strip_query, tcmb_rates, to_incl_vat, write_json)

MATCHES = {"exact", "equivalent", "caveat"}
MARKETPLACES = {"hepsiburada.com", "trendyol.com", "n11.com", "amazon.com.tr", "pazarama.com", "ciceksepeti.com",
                "idefix.com"}


def origin(url: str) -> str:
    p = urlsplit(url if "://" in url else "https://" + url)
    return f"{p.scheme}://{p.netloc}"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def parse_fx(arg):
    out = {}
    for part in (arg or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().upper()] = float(v)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bom", required=True)
    ap.add_argument("--offers-dir", required=True, help="ajanların yazdığı <line_id>.json dosyalarının klasörü")
    ap.add_argument("--out", required=True)
    ap.add_argument("--fx", help="döviz kuru, ör. USD=41.5,EUR=48.2 (verilmezse gerekirse TCMB'den alınır)")
    ap.add_argument("--known-stores", help="varsayılan assets/known_stores.yaml")
    ap.add_argument("--update-known", action="store_true", help="öğrenilen mağaza bilgilerini known_stores.yaml'a yaz")
    a = ap.parse_args()

    bom = read_json(a.bom)
    lines = {ln["line_id"]: ln for ln in bom["lines"]}
    known = load_known_stores(a.known_stores)
    vat_rate = known["defaults"].get("vat_rate", 0.20)
    files = sorted(glob.glob(str(Path(a.offers_dir) / "*.json")))
    if not files:
        log(f"{a.offers_dir} içinde teklif dosyası yok")
        sys.exit(2)

    errs, warns = [], []
    fx, fx_source = parse_fx(a.fx), ("--fx" if a.fx else None)
    offers, searched, notes = {}, {}, {}
    learned: dict[str, dict] = {}   # store_id -> ajanların bulduğu bilgiler
    store_meta: dict[str, dict] = {}
    dropped = {"yalnızca arama özeti": 0, "kur yok": 0}

    for f in files:
        d = read_json(f)
        lid = d.get("line_id")
        if lid not in lines:
            errs.append(f"{Path(f).name}: bom'da olmayan line_id '{lid}'")
            continue
        searched.setdefault(lid, []).extend(d.get("searched", []))
        if d.get("notes"):
            notes[lid] = d["notes"]
        for s in d.get("stores", []) or []:
            if not s.get("url"):
                continue
            sid = store_id_from_url(s["url"])
            info = learned.setdefault(sid, {"url": origin(s["url"])})
            for k in ("name", "free_ship_threshold", "shipping_fee", "source"):
                if s.get(k) not in (None, ""):
                    info[k] = s[k]
        for i, o in enumerate(d.get("offers", []) or []):
            where = f"{Path(f).name} offers[{i}]"
            url = o.get("url") or ""
            if not url.startswith("http"):
                errs.append(f"{where}: 'url' tam ürün adresi olmalı")
                continue
            if o.get("match") not in MATCHES:
                errs.append(f"{where}: 'match' {sorted(MATCHES)} olmalı (uyumsuzları hiç yazma)")
                continue
            if not o.get("reason"):
                errs.append(f"{where}: 'reason' gerekli (başlıktan/sayfadan alıntıyla)")
            price = parse_tr_number(o.get("price"))
            if not price or price <= 0:
                errs.append(f"{where}: geçerli 'price' yok")
                continue
            if o.get("seen_via") == "search_snippet":
                dropped["yalnızca arama özeti"] += 1
                continue
            cur = str(o.get("currency") or "TRY").upper().replace("TL", "TRY")
            if cur != "TRY":
                if cur not in fx and fx_source is None:
                    fx.update(tcmb_rates())
                    fx_source = "TCMB"
                if cur not in fx:
                    dropped["kur yok"] += 1
                    continue
                price_try = round(price * fx[cur], 2)
            else:
                price_try = price
            domain = store_id_from_url(url)
            sid = f"{domain}:{slug(o['seller'])}" if o.get("seller") and domain in MARKETPLACES else domain
            k = known["stores"].get(domain, {})
            vat = o.get("vat_included")
            vat_assumed = vat is None
            if vat is None:
                vat = k.get("vat_included", True) if k.get("vat_included") is not None else True
            pack = o.get("pack_qty")
            pack_conf = "agent"
            if not isinstance(pack, int) or pack < 1:
                pq = parse_pack_qty(o.get("title", ""))
                pack, pack_conf = pq["pack_qty"], pq["confidence"]
            store_meta.setdefault(sid, {"name": (o.get("store") or k.get("name") or domain)
                                        + (f" / {o['seller']}" if sid != domain else ""),
                                        "url": k.get("url") or origin(url),
                                        "domain": domain, "marketplace": domain in MARKETPLACES})
            ukey = (lid, strip_query(url))
            row = {
                "offer_id": f"{lid}:{sid}:{len(offers)}", "line_id": lid, "store_id": sid,
                "title": o.get("title", ""), "url": url,
                "price_listed": price, "currency": cur, "vat_included": vat, "vat_assumed": vat_assumed,
                "price_incl_vat": to_incl_vat(price_try, vat, vat_rate),
                "pack_qty": pack, "pack_confidence": pack_conf,
                "in_stock": o.get("in_stock"), "stock_qty": o.get("stock_qty"),
                "match": o["match"], "reason": o.get("reason", ""),
                "verified": bool(o.get("verified")), "seen_via": o.get("seen_via"),
                "checked_at": o.get("checked_at"),
                **({"fx_rate": fx[cur]} if cur != "TRY" else {}),
            }
            prev = offers.get(ukey)
            if prev is None or (row["verified"] and not prev["verified"]):
                offers[ukey] = row

    # mağaza parametreleri: ajan > known_stores > bilinmiyor
    defaults = known["defaults"]
    stores_out = {}
    for sid, m in store_meta.items():
        k = known["stores"].get(m["domain"], {})
        ln = learned.get(m["domain"], {})
        thr = ln.get("free_ship_threshold", k.get("free_ship_threshold"))
        fee = ln.get("shipping_fee", k.get("shipping_fee"))
        src = ln.get("source") if "shipping_fee" in ln else k.get("shipping_fee_source")
        if m["marketplace"] and "shipping_fee" not in ln:
            fee, src = None, None   # pazaryerinde kargo satıcıya göre değişir
        stores_out[sid] = {**m, "free_ship_threshold": thr, "shipping_fee": fee, "shipping_fee_source": src,
                           "known": bool(k), "last_verified": ln and dt.date.today().isoformat()
                           or k.get("last_verified")}
        if not k and not m["marketplace"]:
            warns.append(f"yeni mağaza: {sid} (known_stores.yaml'da yok)")

    items = sorted(offers.values(), key=lambda r: (r["line_id"], r["price_incl_vat"] / r["pack_qty"]))
    usable_lines = {r["line_id"] for r in items if r["match"] in ("exact", "equivalent") and r["in_stock"] is not False}
    missing = [lid for lid in lines if lid not in usable_lines]
    for lid in missing:
        warns.append(f"{lid} ({lines[lid]['name']}): kullanılabilir (exact/equivalent, stokta) teklif yok -> tasarıma dön")
    unverified = sum(1 for r in items if not r["verified"])

    out = {"generated_at": dt.datetime.now().isoformat(timespec="seconds"), "offers": items, "stores": stores_out,
           "searched": searched, "notes": notes, "lines_without_offers": missing,
           "fx": {"rates": fx, "source": fx_source} if fx else None, "defaults": {
               "shipping_fee_assumed": defaults.get("shipping_fee_assumed", 130), "vat_rate": vat_rate}}

    updated = []
    if a.update_known and learned:
        updated = update_known(learned, store_meta, a.known_stores)

    if errs:
        for e in errs:
            print("HATA:", e)
        sys.exit(1)
    write_json(a.out, out)
    emit({"offers": len(items), "stores": len(stores_out), "files": len(files), "dropped": dropped,
          "unverified_offers": unverified, "lines_without_offers": missing,
          "stores_fee_unknown": sorted(s for s, v in stores_out.items() if v["shipping_fee"] is None),
          "warnings": warns, "known_stores_updated": updated, "out": a.out})


def update_known(learned: dict, store_meta: dict, path=None) -> list[str]:
    """Öğrenilen bilgileri known_stores.yaml'a yaz (başlık yorumları korunur)."""
    import yaml
    p = Path(path or KNOWN_STORES_FILE)
    text = p.read_text(encoding="utf-8")
    head, body = text.split("defaults:", 1)
    data = yaml.safe_load("defaults:" + body)
    by_dom = {store_id_from_url(s["url"]): s for s in data["stores"]}
    today, changed = dt.date.today().isoformat(), []
    for dom, info in learned.items():
        if dom in MARKETPLACES:
            continue
        s = by_dom.get(dom)
        if s is None:
            meta = next((m for m in store_meta.values() if m["domain"] == dom), {})
            s = {"name": info.get("name") or meta.get("name") or dom, "url": info.get("url") or f"https://{dom}",
                 "focus": [], "free_ship_threshold": None, "shipping_fee": None,
                 "notes": "araştırma ajanı tarafından eklendi", "last_verified": today}
            data["stores"].append(s)
            by_dom[dom] = s
        for k in ("free_ship_threshold", "shipping_fee"):
            if info.get(k) is not None and s.get(k) != info[k]:
                s[k] = info[k]
                if k == "shipping_fee":
                    s["shipping_fee_source"] = f"{info.get('source', 'ajan')} {today}"
                s["last_verified"] = today
                changed.append(dom)
    p.write_text(head + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    return sorted(set(changed))


if __name__ == "__main__":
    main()
