#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["scipy>=1.9", "numpy", "pyyaml>=6"]
# ///
"""Kargo dahil en ucuz çok-mağazalı sepeti bul (Internet Shopping Optimization Problem, MILP).

Girdi : bom.json, offers.json (merge_offers.py çıktısı; yalnızca exact/equivalent ve stokta olmayanı
        dışlanmış teklifler kullanılır; mağaza eşik/kargo bilgisi offers.json'daki "stores" bölümünden)
Çıktı : plan.json (senaryolar, atamalar, mağaza sepetleri, referans karşılaştırmalar, duyarlılık)

Model (x: kalem i mağaza s'den, y: mağaza açık, f: ücretsiz kargo eşiği aşıldı, u: karşılanamadı):
  min  Σ cost[i,s]·x[i,s] + Σ fee[s]·(y[s] − f[s]) + ε·Σ y[s] + P·Σ u[i]
  s.t. Σ_s x[i,s] + u[i] = 1                 her kalem tam bir mağazadan
       x[i,s] ≤ y[s] ,  f[s] ≤ y[s]
       threshold[s]·f[s] ≤ Σ_i cost[i,s]·x[i,s]
  cost[i,s] = mağaza s'deki uygun tekliflerin en ucuzu: ceil(adet / paket) · paket fiyatı (KDV dahil).
  En iyi 3 senaryo: her çözümden sonra aynı mağaza kümesini yasaklayan kesik eklenir.

Örnek:
  python scripts/optimize_cart.py --bom W/bom.json --offers W/offers.json --out W/plan.json
Seçenekler: --exclude robo90.com,n11.com  --force L01=robotistan.com  --top 3  --default-fee 130
            --fee robotistan.com=149  --threshold market.samm.com=1000   (sepette görülen değerler)
Mağaza kimliği = alan adı (offers.json'daki "stores" anahtarları).
Çıkış kodu: 0 = çözüldü, 1 = girdi hatası, 4 = çözücü başarısız
"""
from __future__ import annotations

import argparse
import datetime as dt
import itertools
import math
import sys

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from bomlib import emit, log, read_json, write_json

EPS_STORE = 0.01      # TL; eşit maliyette daha az mağazayı tercih ettiren küçük ceza
UNCOVERED_PENALTY = 1e6


# ------------------------------------------------------------------ veri hazırlığı

def build_offers(bom, offers_doc, excluded, allow_unknown_stock=True):
    """Kalem x mağaza için en ucuz uygun teklifi seç. Dönüş: ({(line, store): offer}, tüm uygun teklifler)."""
    qty = {ln["line_id"]: ln["qty_total"] for ln in bom["lines"]}
    usable, best = [], {}
    for c in offers_doc["offers"]:
        if c["match"] not in ("exact", "equivalent") or c["store_id"] in excluded:
            continue
        if c["in_stock"] is False or (c["in_stock"] is None and not allow_unknown_stock):
            continue
        if c["line_id"] not in qty:
            continue
        pack = c.get("pack_qty") or 1
        packs = math.ceil(qty[c["line_id"]] / pack)
        if c.get("stock_qty") is not None and c["stock_qty"] < packs:
            continue  # yetersiz stok (bölme desteklenmiyor)
        o = dict(c, pack_qty=pack, packs=packs, line_cost=round(packs * c["price_incl_vat"], 2),
                 match_class=c["match"], match_reason=c.get("reason", ""))
        usable.append(o)
        key = (c["line_id"], c["store_id"])
        if key not in best or o["line_cost"] < best[key]["line_cost"]:
            best[key] = o
    return best, usable


def caveats(offers_doc):
    """'caveat' eşleşmeler: kullanıcı onayı gerektiren alternatifler (optimizasyona girmez)."""
    out = [{"line_id": c["line_id"], "store_id": c["store_id"], "title": c["title"], "url": c["url"],
            "price_incl_vat": c["price_incl_vat"], "pack_qty": c.get("pack_qty", 1), "in_stock": c["in_stock"],
            "reason": c.get("reason", "")} for c in offers_doc["offers"] if c["match"] == "caveat"]
    return sorted(out, key=lambda r: (r["line_id"], r["price_incl_vat"]))


def store_params(sids, stores, default_fee, fee_over=None, thr_over=None):
    """Kargo parametreleri; --fee / --threshold ile kullanıcının sepette gördüğü değerler kaydı ezer."""
    fee_over, thr_over = fee_over or {}, thr_over or {}
    p = {}
    for s in sids:
        st = stores[s]
        fee = fee_over.get(s, st.get("shipping_fee"))
        thr = thr_over.get(s, st.get("free_ship_threshold"))
        p[s] = {"fee": float(fee if fee is not None else default_fee), "fee_assumed": fee is None,
                "threshold": thr or None}
    return p


def parse_overrides(items, stores):
    out = {}
    for it in items:
        sid, val = it.split("=", 1)
        if sid not in stores:
            log(f"bilinmeyen mağaza '{sid}'")
            sys.exit(1)
        out[sid] = float(val)
    return out


# ------------------------------------------------------------------ MILP

class Model:
    def __init__(self, lines, sids, best, sp, forced):
        self.lines, self.sids, self.best, self.sp = lines, sids, best, sp
        self.pairs = [(i, s) for i in lines for s in sids if (i, s) in best
                      and (i not in forced or forced[i] == s)]
        self.thr_sids = [s for s in sids if sp[s]["threshold"]]
        n = 0
        self.ix = {}
        for p in self.pairs:
            self.ix[("x",) + p] = n; n += 1
        for s in sids:
            self.ix[("y", s)] = n; n += 1
        for s in self.thr_sids:
            self.ix[("f", s)] = n; n += 1
        for i in lines:
            self.ix[("u", i)] = n; n += 1
        self.n = n
        self.extra = []  # (row, lb, ub)

    def cost(self, i, s):
        return self.best[(i, s)]["line_cost"]

    def solve(self, time_limit=60):
        n, ix = self.n, self.ix
        c = np.zeros(n)
        for (i, s) in self.pairs:
            c[ix[("x", i, s)]] = self.cost(i, s)
        for s in self.sids:
            c[ix[("y", s)]] = self.sp[s]["fee"] + EPS_STORE
        for s in self.thr_sids:
            c[ix[("f", s)]] = -self.sp[s]["fee"]
        for i in self.lines:
            c[ix[("u", i)]] = UNCOVERED_PENALTY
        rows, lb, ub = [], [], []

        def add(coefs, lo, hi):
            r = np.zeros(n)
            for k, v in coefs:
                r[k] += v
            rows.append(r); lb.append(lo); ub.append(hi)

        for i in self.lines:
            add([(ix[("x", i, s)], 1) for s in self.sids if ("x", i, s) in ix] + [(ix[("u", i)], 1)], 1, 1)
        for (i, s) in self.pairs:
            add([(ix[("x", i, s)], 1), (ix[("y", s)], -1)], -np.inf, 0)
        for s in self.thr_sids:
            add([(ix[("f", s)], 1), (ix[("y", s)], -1)], -np.inf, 0)
            add([(ix[("f", s)], self.sp[s]["threshold"])] +
                [(ix[("x", i, s)], -self.cost(i, s)) for i in self.lines if ("x", i, s) in ix], -np.inf, 0)
        for coefs, lo, hi in self.extra:
            add(coefs, lo, hi)
        res = milp(c, constraints=LinearConstraint(np.array(rows), lb, ub),
                   integrality=np.ones(n), bounds=Bounds(0, 1),
                   options={"time_limit": time_limit, "disp": False})
        if res.x is None:
            return None
        x = np.round(res.x).astype(int)
        # scipy #22812: 'optimal' deyip sınırları ihlal edebiliyor -> kontrol et
        if (x < 0).any() or (x > 1).any():
            raise RuntimeError("çözücü sınır dışı değer döndürdü")
        return x

    def forbid_store_set(self, x):
        """Aynı açık mağaza kümesini yasakla (bir sonraki en iyi senaryo için)."""
        opened = [s for s in self.sids if x[self.ix[("y", s)]] == 1]
        closed = [s for s in self.sids if x[self.ix[("y", s)]] == 0]
        coefs = [(self.ix[("y", s)], -1) for s in opened] + [(self.ix[("y", s)], 1) for s in closed]
        self.extra.append((coefs, 1 - len(opened), np.inf))

    def no_ship_fee(self, s):
        """Mağaza s kargo ücreti ödemesin: y[s] − f[s] ≤ 0."""
        coefs = [(self.ix[("y", s)], 1)] + ([(self.ix[("f", s)], -1)] if ("f", s) in self.ix else [])
        self.extra.append((coefs, -np.inf, 0))

    def decode(self, x, bom_lines):
        assign, uncovered, baskets = [], [], {}
        for i in self.lines:
            if x[self.ix[("u", i)]]:
                uncovered.append(i)
                continue
            for s in self.sids:
                k = ("x", i, s)
                if k in self.ix and x[self.ix[k]]:
                    o = self.best[(i, s)]
                    assign.append({"line_id": i, "name": bom_lines[i]["name"], "qty_needed": bom_lines[i]["qty_total"],
                                   "store_id": s, "offer_id": o.get("offer_id", o.get("cand_id")), "title": o["title"], "url": o["url"],
                                   "pack_qty": o["pack_qty"], "packs": o["packs"],
                                   "unit_price": o["price_incl_vat"], "line_cost": o["line_cost"],
                                   "in_stock": o["in_stock"], "stock_qty": o.get("stock_qty"),
                                   "verified": o.get("verified", False), "match_class": o["match_class"]})
                    baskets.setdefault(s, 0.0)
                    baskets[s] += o["line_cost"]
        stores_out, items_cost, ship = [], 0.0, 0.0
        for s, sub in sorted(baskets.items(), key=lambda kv: -kv[1]):
            thr = self.sp[s]["threshold"]
            free = bool(thr) and sub >= thr - 1e-6
            fee = 0.0 if free else self.sp[s]["fee"]
            stores_out.append({"store_id": s, "subtotal": round(sub, 2), "threshold": thr, "free_shipping": free,
                               "shipping": fee, "fee_assumed": self.sp[s]["fee_assumed"] and not free,
                               "gap_to_threshold": round(max(0.0, thr - sub), 2) if thr else None,
                               "total": round(sub + fee, 2)})
            items_cost += sub
            ship += fee
        return {"items_cost": round(items_cost, 2), "shipping": round(ship, 2),
                "total": round(items_cost + ship, 2), "stores": stores_out,
                "assignment": sorted(assign, key=lambda r: (r["store_id"], r["line_id"])),
                "uncovered": uncovered}


# ------------------------------------------------------------------ referanslar ve kaba kuvvet

def evaluate(assign_map, best, sp):
    """{line: store} atamasının kargo dahil maliyeti."""
    baskets = {}
    for i, s in assign_map.items():
        baskets[s] = baskets.get(s, 0) + best[(i, s)]["line_cost"]
    total = 0.0
    for s, sub in baskets.items():
        thr = sp[s]["threshold"]
        total += sub + (0 if thr and sub >= thr - 1e-6 else sp[s]["fee"])
    return round(total, 2)


def brute_force(lines, sids, best, sp):
    """Tüm atamaları dener (yalnızca küçük örnekler / testler için)."""
    options = [[s for s in sids if (i, s) in best] for i in lines]
    best_total, best_map = math.inf, None
    for combo in itertools.product(*options):
        m = dict(zip(lines, combo))
        t = evaluate(m, best, sp)
        if t < best_total - 1e-9:
            best_total, best_map = t, m
    return best_total, best_map


def baselines(lines, sids, best, sp):
    out = {}
    cheapest = {}
    for i in lines:
        opts = [(best[(i, s)]["line_cost"], s) for s in sids if (i, s) in best]
        if opts:
            cheapest[i] = min(opts)[1]
    out["cheapest_each"] = {"total": evaluate(cheapest, best, sp),
                            "stores": sorted(set(cheapest.values())),
                            "covered": len(cheapest), "note": "her kalem kendi en ucuz mağazasından"}
    singles = []
    for s in sids:
        if all((i, s) in best for i in lines):
            singles.append((evaluate({i: s for i in lines}, best, sp), s))
    out["best_single_store"] = ({"total": min(singles)[0], "store": min(singles)[1]} if singles
                                else {"total": None, "note": "tüm kalemleri tek başına karşılayan mağaza yok"})
    return out


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bom", required=True)
    ap.add_argument("--offers", required=True, help="merge_offers.py çıktısı")
    ap.add_argument("--out", required=True)
    ap.add_argument("--exclude", default="", help="virgülle hariç tutulacak mağazalar")
    ap.add_argument("--force", action="append", default=[], help="L01=robotistan (kalemi mağazaya sabitle)")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--default-fee", type=float, help="yayımlanmamış kargo ücreti varsayımı (TL)")
    ap.add_argument("--fee", action="append", default=[], help="robotistan=89.9 (sepette görülen kargo ücreti)")
    ap.add_argument("--threshold", action="append", default=[], help="samm=1000 (güncel ücretsiz kargo eşiği; 0 = yok)")
    ap.add_argument("--require-known-stock", action="store_true", help="stok durumu bilinmeyenleri kullanma")
    ap.add_argument("--time-limit", type=float, default=60)
    a = ap.parse_args()

    bom, offers_doc = read_json(a.bom), read_json(a.offers)
    stores = offers_doc["stores"]
    default_fee = (a.default_fee if a.default_fee is not None
                   else offers_doc.get("defaults", {}).get("shipping_fee_assumed", 130))
    bom_lines = {ln["line_id"]: ln for ln in bom["lines"]}
    excluded = {s for s in a.exclude.split(",") if s}
    forced = {}
    for f in a.force:
        lid, sid = f.split("=", 1)
        if lid not in bom_lines or sid not in stores:
            log(f"--force {f}: kalem veya mağaza bilinmiyor")
            sys.exit(1)
        forced[lid] = sid

    best, usable = build_offers(bom, offers_doc, excluded, not a.require_known_stock)
    lines = list(bom_lines)
    sids = sorted({s for (_, s) in best})
    if not sids:
        log("Kullanılabilir teklif yok: offers.json'da exact/equivalent, stokta olan teklif bulunmalı.")
        sys.exit(1)
    sp = store_params(sids, stores, default_fee, parse_overrides(a.fee, stores), parse_overrides(a.threshold, stores))
    no_offer = [i for i in lines if not any((i, s) in best for s in sids)]

    model = Model(lines, sids, best, sp, forced)
    scenarios = []
    for _ in range(a.top * 5):  # eksik kalemli kümeler atlanacağı için birkaç deneme payı
        if len(scenarios) >= a.top:
            break
        x = model.solve(a.time_limit)
        if x is None:
            if not scenarios:
                log("Çözücü sonuç bulamadı")
                sys.exit(4)
            break
        model.forbid_store_set(x)
        sc = model.decode(x, bom_lines)
        # alternatif senaryo, optimumdan daha fazla kalemi karşılıksız bırakıyorsa gösterilmez
        if scenarios and len(sc["uncovered"]) > len(scenarios[0]["uncovered"]):
            continue
        sc["rank"] = len(scenarios) + 1
        scenarios.append(sc)

    opt = scenarios[0]
    # duyarlılık: optimumda kargo ödeyen ve ücreti varsayılan olan her mağaza için başa baş ücret
    sensitivity = []
    for st in opt["stores"]:
        if st["fee_assumed"] and st["shipping"] > 0:
            m2 = Model(lines, sids, best, sp, forced)
            m2.no_ship_fee(st["store_id"])
            x2 = m2.solve(a.time_limit)
            if x2 is None:
                continue
            alt = m2.decode(x2, bom_lines)
            if len(alt["uncovered"]) > len(opt["uncovered"]):
                continue
            base_wo_fee = opt["total"] - st["shipping"]
            sensitivity.append({
                "store_id": st["store_id"], "assumed_fee": st["shipping"],
                "break_even_fee": round(alt["total"] - base_wo_fee, 2),
                "alternative_total": alt["total"],
                "alternative_stores": [s["store_id"] for s in alt["stores"]],
                "text": (f"{stores[st['store_id']]['name']} kargo ücreti "
                         f"{alt['total'] - base_wo_fee:.0f} TL'yi aşarsa alternatif plan "
                         f"({', '.join(s['store_id'] for s in alt['stores'])}) daha ucuz: {alt['total']:.2f} TL"),
            })

    tips = []
    for st in opt["stores"]:
        if st["threshold"] and not st["free_shipping"] and st["gap_to_threshold"] <= st["shipping"] * 3:
            tips.append(f"{stores[st['store_id']]['name']}: ücretsiz kargoya {st['gap_to_threshold']:.2f} TL kaldı "
                        f"(kargo {st['shipping']:.0f} TL). Zaten lazım olacak bir ürün eklemek veya ekip "
                        f"siparişiyle birleştirmek kargoyu sıfırlayabilir.")

    plan = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "project": bom.get("project"), "boards": bom.get("boards", 1), "design": bom.get("design") or {},
        "params": {"default_fee": default_fee, "fee_overrides": a.fee, "threshold_overrides": a.threshold, "excluded": sorted(excluded), "forced": forced,
                   "require_known_stock": a.require_known_stock},
        "lines": bom["lines"],
        "stores": {s: {"name": stores[s]["name"], "url": stores[s]["url"], **sp[s],
                       "fee_source": stores[s].get("shipping_fee_source"),
                       "last_verified": str(stores[s].get("last_verified"))} for s in sids},
        "scenarios": scenarios,
        "baselines": baselines(lines, sids, best, sp),
        "sensitivity": sensitivity,
        "tips": tips,
        "lines_without_offers": no_offer,
        "offers": sorted(usable, key=lambda o: (o["line_id"], o["line_cost"])),
        "caveats": caveats(offers_doc),
        "searched": offers_doc.get("searched", {}),
        "research_notes": offers_doc.get("notes", {}),
        "fx": offers_doc.get("fx"),
    }
    write_json(a.out, plan)
    emit({"total": opt["total"], "items_cost": opt["items_cost"], "shipping": opt["shipping"],
          "stores": [(s["store_id"], s["subtotal"], "ücretsiz" if s["free_shipping"] else f"+{s['shipping']}")
                     for s in opt["stores"]],
          "uncovered": opt["uncovered"], "lines_without_offers": no_offer,
          "alternatives": [{"rank": s["rank"], "total": s["total"], "stores": [x["store_id"] for x in s["stores"]]}
                           for s in scenarios[1:]],
          "baselines": plan["baselines"], "sensitivity": [s["text"] for s in sensitivity], "tips": tips,
          # sonucu bilinmeyen kargo ücretine bağlı mağazalar: ücreti sepetten öğren, sonra yeniden çöz
          **({"probe_stores": [x["store_id"] for x in sensitivity]} if sensitivity else {}),
          "out": a.out})


if __name__ == "__main__":
    main()
