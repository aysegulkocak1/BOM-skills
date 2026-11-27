#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1", "pyyaml>=6"]
# ///
"""plan.json'dan linkli, formüllü BOM / sepet Excel'i üret.

Sayfalar:
  Özet         mağaza başına ara toplam (SUMIFS), eşiğe kalan, kargo, toplam; genel toplam
  Tasarım      tasarım özeti, gereksinimler, varsayımlar, güç bütçesi, her parçanın gerekçesi ve muadilleri
  Sepet        kalem başına seçili mağaza (açılır liste ile değiştirilebilir), adet düzenlenebilir;
               fiyat/paket/link Teklifler'den INDEX/MATCH ile gelir -> değişiklikte toplamlar güncellenir
  Teklifler    tüm uygun teklifler (kalem x mağaza en ucuzu 'anahtar' sütununda), linkli
  Senaryolar   en iyi 3 senaryo, referanslar (her parça en ucuz / tek mağaza), duyarlılık, öneriler
  Alternatifler  dikkat gerektiren (caveat) eşleşmeler ve teklifsiz kalemler
  Kaynaklar    bakılan mağazalar, eşik/ücret varsayımları, fiyat tarihi, uyarılar

Formüller İngilizce yazılır (Türkçe Excel'de ETOPLA vb. olarak görünür), dinamik dizi fonksiyonu yok.
Örnek:  uv run scripts/build_xlsx.py --plan work/plan.json --out "BOM_sepet.xlsx"
"""
from __future__ import annotations

import argparse

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.properties import CalcProperties
from openpyxl.worksheet.datavalidation import DataValidation

from bomlib import emit, read_json

TL = '#,##0.00 "TL"'
HEAD = PatternFill("solid", fgColor="1F4E78")
HFONT = Font(bold=True, color="FFFFFF")
RED = PatternFill("solid", fgColor="F8CBAD")
GREEN = PatternFill("solid", fgColor="C6EFCE")
ORANGE = PatternFill("solid", fgColor="FFE699")
BOLD = Font(bold=True)
STOCK = {True: "var", False: "yok", None: "?"}


def header(ws, cols, widths, row=1):
    for j, (c, w) in enumerate(zip(cols, widths), 1):
        cell = ws.cell(row=row, column=j, value=c)
        cell.fill, cell.font = HEAD, HFONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def link(cell, url, text):
    cell.value = text
    if url:
        cell.hyperlink = url
        cell.style = "Hyperlink"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenario", type=int, default=1, help="Sepet sayfasına yazılacak senaryo (1 = en ucuz)")
    a = ap.parse_args()

    plan = read_json(a.plan)
    sc = next(s for s in plan["scenarios"] if s["rank"] == a.scenario)
    stores = plan["stores"]
    sids = sorted(stores, key=lambda s: stores[s]["name"].lower())
    lines = {ln["line_id"]: ln for ln in plan["lines"]}
    chosen = {r["line_id"]: r for r in sc["assignment"]}

    wb = Workbook()
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    ws_sum = wb.active
    ws_sum.title = "Özet"
    ws_des = wb.create_sheet("Tasarım")
    ws_cart = wb.create_sheet("Sepet")
    ws_off = wb.create_sheet("Teklifler")
    ws_scn = wb.create_sheet("Senaryolar")
    ws_alt = wb.create_sheet("Alternatifler")
    ws_src = wb.create_sheet("Kaynaklar")

    # ------------------------------------------------ Teklifler
    off_cols = ["Anahtar", "Kalem", "Mağaza", "Ürün", "Paket fiyatı (KDV dahil)", "Paket adedi", "Stok",
                "Stok adedi", "Eşleşme", "Gerekçe", "Teyit", "URL"]
    header(ws_off, off_cols, [16, 8, 16, 60, 14, 9, 7, 9, 11, 50, 8, 10])
    seen_keys = set()
    r = 2
    for o in plan["offers"]:  # line_id, line_cost sıralı -> ilk görülen (kalem, mağaza) en ucuzu
        key = f"{o['line_id']}|{o['store_id']}"
        ws_off.cell(r, 1, key if key not in seen_keys else "")
        seen_keys.add(key)
        ws_off.cell(r, 2, o["line_id"])
        ws_off.cell(r, 3, o["store_id"])
        link(ws_off.cell(r, 4), o["url"], o["title"])
        ws_off.cell(r, 5, o["price_incl_vat"]).number_format = TL
        ws_off.cell(r, 6, o["pack_qty"])
        ws_off.cell(r, 7, STOCK[o["in_stock"]])
        ws_off.cell(r, 8, o.get("stock_qty"))
        ws_off.cell(r, 9, o["match_class"])
        ws_off.cell(r, 10, o.get("match_reason", ""))
        ws_off.cell(r, 11, "evet" if o.get("verified") else "hayır")
        ws_off.cell(r, 12, o["url"])
        r += 1
    off_last = max(r - 1, 2)
    ws_off.auto_filter.ref = f"A1:L{off_last}"
    ws_off.conditional_formatting.add(f"G2:G{off_last}", CellIsRule(operator="equal", formula=['"?"'], fill=ORANGE))
    rng = lambda col: f"Teklifler!${col}$2:${col}${off_last}"  # noqa: E731

    # ------------------------------------------------ Sepet
    cart_cols = ["Kalem", "Parça", "Gereken miktar", "Mağaza (seç)", "İlan fiyatı", "İlandaki miktar", "Alınacak ilan",
                 "Tutar", "Ürün linki", "Ürün (optimizer seçimi)", "Stok", "Teyit", "Neden bu parça / not", "Alındı"]
    header(ws_cart, cart_cols, [8, 32, 9, 16, 13, 9, 9, 13, 9, 55, 7, 7, 50, 8])
    dv_store = DataValidation(type="list", formula1=f'"{",".join(sids)}"', allow_blank=True)
    dv_done = DataValidation(type="list", formula1='"✓"', allow_blank=True)
    ws_cart.add_data_validation(dv_store)
    ws_cart.add_data_validation(dv_done)
    order = sorted(lines, key=lambda lid: (chosen[lid]["store_id"] if lid in chosen else "~", lid))
    r = 2
    for lid in order:
        ln, ch = lines[lid], chosen.get(lid)
        ws_cart.cell(r, 1, lid)
        unit = ln.get("unit", "adet")
        ws_cart.cell(r, 2, ln["name"] + (f" ({unit})" if unit != "adet" else ""))
        ws_cart.cell(r, 3, ln["qty_total"])
        ws_cart.cell(r, 4, ch["store_id"] if ch else "")
        key = f'$A{r}&"|"&$D{r}'
        m = f"MATCH({key},{rng('A')},0)"
        ws_cart.cell(r, 5, f'=IFERROR(INDEX({rng("E")},{m}),"teklif yok")').number_format = TL
        ws_cart.cell(r, 6, f'=IFERROR(INDEX({rng("F")},{m}),"")')
        ws_cart.cell(r, 7, f'=IF(ISNUMBER(F{r}),ROUNDUP(C{r}/F{r},0),"")')
        ws_cart.cell(r, 8, f'=IF(ISNUMBER(E{r}),E{r}*G{r},0)').number_format = TL
        ws_cart.cell(r, 9, f'=IFERROR(HYPERLINK(INDEX({rng("L")},{m}),"aç"),"")')
        if ch:
            link(ws_cart.cell(r, 10), ch["url"], ch["title"])
            ws_cart.cell(r, 11, STOCK[ch["in_stock"]] + (f" ({ch['stock_qty']})" if ch.get("stock_qty") else ""))
            ws_cart.cell(r, 12, "evet" if ch.get("verified") else "hayır")
        ws_cart.cell(r, 13, " — ".join(x for x in (ln.get("why"), ln.get("notes")) if x))
        dv_store.add(f"D{r}")
        dv_done.add(f"N{r}")
        r += 1
    cart_last = r - 1
    ws_cart.cell(r, 7, "Toplam").font = BOLD
    c = ws_cart.cell(r, 8, f"=SUM(H2:H{cart_last})")
    c.number_format, c.font = TL, BOLD
    ws_cart.conditional_formatting.add(f"E2:E{cart_last}",
                                       CellIsRule(operator="equal", formula=['"teklif yok"'], fill=RED))
    ws_cart.conditional_formatting.add(f"A2:N{cart_last}", FormulaRule(formula=[f'$N2="✓"'], fill=GREEN))
    ws_cart.auto_filter.ref = f"A1:N{cart_last}"

    # ------------------------------------------------ Özet
    ws_sum["A1"] = f"{plan.get('project') or 'Proje'} — kargo dahil en ucuz sepet"
    ws_sum["A1"].font = Font(bold=True, size=14)
    ws_sum["A2"] = (f"Oluşturma: {plan['generated_at']}  ·  Fiyatlar KDV dahil  ·  Senaryo {a.scenario}  ·  "
                    f"Sepet sayfasında mağaza veya adet değiştirirsen toplamlar güncellenir.")
    sum_cols = ["Mağaza", "Ara toplam", "Ücretsiz kargo eşiği", "Eşiğe kalan", "Kargo ücreti (eşik altı)",
                "Ücret varsayım mı?", "Kargo", "Toplam", "Kalem sayısı", "Site"]
    header(ws_sum, sum_cols, [22, 14, 14, 13, 14, 11, 11, 14, 9, 30], row=4)
    used = {s["store_id"] for s in sc["stores"]}
    r = 5
    for s in sorted(sids, key=lambda x: (x not in used, stores[x]["name"].lower())):
        st = stores[s]
        ws_sum.cell(r, 1, s)
        ws_sum.cell(r, 2, f'=SUMIFS(Sepet!$H$2:$H${cart_last},Sepet!$D$2:$D${cart_last},A{r})').number_format = TL
        ws_sum.cell(r, 3, st["threshold"]).number_format = TL
        ws_sum.cell(r, 4, f'=IF(OR(B{r}=0,C{r}=""),"",MAX(0,C{r}-B{r}))').number_format = TL
        ws_sum.cell(r, 5, st["fee"]).number_format = TL
        ws_sum.cell(r, 6, "evet" if st["fee_assumed"] else "hayır")
        ws_sum.cell(r, 7, f'=IF(B{r}=0,0,IF(AND(C{r}<>"",B{r}>=C{r}),0,E{r}))').number_format = TL
        ws_sum.cell(r, 8, f"=B{r}+G{r}").number_format = TL
        ws_sum.cell(r, 9, f'=COUNTIFS(Sepet!$D$2:$D${cart_last},A{r})')
        link(ws_sum.cell(r, 10), st["url"], st["name"])
        r += 1
    sum_last = r - 1
    ws_sum.cell(r, 1, "GENEL TOPLAM").font = BOLD
    for col in ("B", "G", "H"):
        c = ws_sum[f"{col}{r}"]
        c.value, c.number_format, c.font = f"=SUM({col}5:{col}{sum_last})", TL, BOLD
    total_row = r
    ws_sum.cell(r + 2, 1, "Optimizer sonucu (statik, kontrol için):")
    ws_sum.cell(r + 2, 8, sc["total"]).number_format = TL
    ws_sum.cell(r + 3, 1, "Fark (0 olmalı; mağaza/adet değiştirdiysen farklı olur):")
    ws_sum.cell(r + 3, 8, f"=H{total_row}-H{r + 2}").number_format = TL
    ws_sum.conditional_formatting.add(f"D5:D{sum_last}", CellIsRule(operator="greaterThan", formula=["0"], fill=RED))
    ws_sum.conditional_formatting.add(f"F5:F{sum_last}", CellIsRule(operator="equal", formula=['"evet"'], fill=ORANGE))
    note_r = r + 5
    notes = ["Notlar:"] + [f"• {t}" for t in plan.get("tips", [])] + \
            [f"• {s['text']}" for s in plan.get("sensitivity", [])]
    if any(stores[s]["fee_assumed"] for s in used):
        notes.append(f"• Turuncu 'evet' satırlarındaki kargo ücreti yayımlanmamış; {plan['params']['default_fee']:.0f} "
                     f"TL varsayıldı. Sepette gördüğün ücreti E sütununa yazarsan toplam güncellenir.")
    if plan.get("lines_without_offers"):
        notes.append(f"• Teklif bulunamayan kalemler: {', '.join(plan['lines_without_offers'])} (Alternatifler sayfası)")
    for i, t in enumerate(notes):
        ws_sum.cell(note_r + i, 1, t)

    # ------------------------------------------------ Tasarım
    des = plan.get("design") or {}
    ws_des["A1"] = f"{plan.get('project') or 'Proje'} — tasarım ve malzeme seçimi"
    ws_des["A1"].font = Font(bold=True, size=14)
    ws_des.column_dimensions["A"].width = 28
    for col, w in zip("BCDEF", (40, 10, 12, 12, 40)):
        ws_des.column_dimensions[col].width = w
    r = 3
    if des.get("summary"):
        ws_des.cell(r, 1, "Özet").font = BOLD
        ws_des.cell(r, 2, des["summary"])
        r += 2
    for key, label in (("requirements", "Gereksinimler"), ("assumptions", "Varsayımlar")):
        if des.get(key):
            ws_des.cell(r, 1, label).font = BOLD
            for item in des[key]:
                ws_des.cell(r, 2, f"• {item}")
                r += 1
            r += 1
    if des.get("power_budget"):
        ws_des.cell(r, 1, "Güç bütçesi").font = BOLD
        r += 1
        for j, h in enumerate(("Yük", "Gerilim (V)", "Tepe akım (A)", "Ort. akım (A)"), 1):
            c = ws_des.cell(r, j, h)
            c.fill, c.font = HEAD, HFONT
        r += 1
        for row in des["power_budget"]:
            for j, k in enumerate(("load", "v", "a_peak", "a_avg"), 1):
                ws_des.cell(r, j, row.get(k))
            r += 1
        r += 1
    if des.get("notes"):
        ws_des.cell(r, 1, "Notlar").font = BOLD
        ws_des.cell(r, 2, des["notes"])
        r += 2
    ws_des.cell(r, 1, "Parça seçimleri").font = BOLD
    r += 1
    for j, h in enumerate(("Kalem", "Parça", "Adet", "Alt sistem", "Öncelik", "Neden / muadiller"), 1):
        c = ws_des.cell(r, j, h)
        c.fill, c.font = HEAD, HFONT
    r += 1
    for ln in plan["lines"]:
        ws_des.cell(r, 1, ln["line_id"])
        ws_des.cell(r, 2, ln["name"])
        ws_des.cell(r, 3, ln["qty_total"])
        ws_des.cell(r, 4, ln.get("subsystem", ln.get("category")))
        ws_des.cell(r, 5, ln.get("priority"))
        alts = ln.get("alternatives") or []
        ws_des.cell(r, 6, (ln.get("why") or "") + (f"  | Muadil: {'; '.join(alts)}" if alts else ""))
        r += 1

    # ------------------------------------------------ Senaryolar
    header(ws_scn, ["Sıra", "Toplam", "Parça", "Kargo", "Mağazalar (ara toplam / kargo)"], [6, 14, 14, 11, 90])
    r = 2
    for s in plan["scenarios"]:
        ws_scn.cell(r, 1, s["rank"])
        for j, k in ((2, "total"), (3, "items_cost"), (4, "shipping")):
            ws_scn.cell(r, j, s[k]).number_format = TL
        ws_scn.cell(r, 5, "; ".join(f"{x['store_id']} {x['subtotal']:.2f} / "
                                    f"{'ücretsiz' if x['free_shipping'] else x['shipping']}" for x in s["stores"]))
        r += 1
    r += 1
    ws_scn.cell(r, 1, "Karşılaştırma").font = BOLD
    b = plan["baselines"]
    ce = b["cheapest_each"]
    ws_scn.cell(r + 1, 1, "Her parça en ucuz yerden (kargo dahil)")
    ws_scn.cell(r + 1, 2, ce["total"]).number_format = TL
    ws_scn.cell(r + 1, 5, ", ".join(ce["stores"]))
    bs = b["best_single_store"]
    ws_scn.cell(r + 2, 1, "Tek mağazadan")
    ws_scn.cell(r + 2, 2, bs.get("total")).number_format = TL
    ws_scn.cell(r + 2, 5, bs.get("store") or bs.get("note", ""))
    r += 4
    for t in [x["text"] for x in plan.get("sensitivity", [])] + plan.get("tips", []):
        ws_scn.cell(r, 1, t)
        r += 1

    # ------------------------------------------------ Alternatifler
    header(ws_alt, ["Kalem", "Mağaza", "Ürün", "Fiyat", "Paket", "Stok", "Neden dikkat?"], [8, 16, 60, 13, 7, 7, 60])
    r = 2
    for c_ in plan.get("caveats", []):
        ws_alt.cell(r, 1, c_["line_id"])
        ws_alt.cell(r, 2, c_["store_id"])
        link(ws_alt.cell(r, 3), c_["url"], c_["title"])
        ws_alt.cell(r, 4, c_["price_incl_vat"]).number_format = TL
        ws_alt.cell(r, 5, c_["pack_qty"])
        ws_alt.cell(r, 6, STOCK[c_["in_stock"]])
        ws_alt.cell(r, 7, c_["reason"])
        r += 1
    for lid in plan.get("lines_without_offers", []):
        ws_alt.cell(r, 1, lid)
        ws_alt.cell(r, 3, f"{lines[lid]['name']}: uygun teklif bulunamadı")
        ws_alt.cell(r, 3).fill = RED
        r += 1

    # ------------------------------------------------ Kaynaklar
    header(ws_src, ["Mağaza", "Site", "Eşik", "Kargo ücreti", "Varsayım?", "Ücret kaynağı", "Kontrol tarihi"],
           [22, 30, 12, 12, 10, 30, 16])
    r = 2
    for s in sids:
        st = stores[s]
        ws_src.cell(r, 1, s)
        link(ws_src.cell(r, 2), st["url"], st["url"])
        ws_src.cell(r, 3, st["threshold"])
        ws_src.cell(r, 4, st["fee"])
        ws_src.cell(r, 5, "evet" if st["fee_assumed"] else "hayır")
        ws_src.cell(r, 6, st.get("fee_source") or ("varsayım" if st["fee_assumed"] else ""))
        ws_src.cell(r, 7, st.get("last_verified"))
        r += 1
    r += 1
    ws_src.cell(r, 1, "Kalem başına araştırma (nerelere bakıldı)").font = BOLD
    r += 1
    for lid, sl in plan.get("searched", {}).items():
        ws_src.cell(r, 1, lid)
        ws_src.cell(r, 2, "; ".join(sl))
        note = plan.get("research_notes", {}).get(lid)
        if note:
            ws_src.cell(r, 6, note)
        r += 1
    if plan.get("fx"):
        r += 1
        ws_src.cell(r, 1, "Döviz kuru")
        ws_src.cell(r, 2, ", ".join(f"{k}={v}" for k, v in plan["fx"]["rates"].items()) + f" ({plan['fx']['source']})")
        r += 1
    r += 1
    for t in ["Fiyatlar toplama anındaki KDV dahil fiyatlardır; USD/EUR bazlı ürünlerin TL fiyatı kurla günlük değişir.",
              "Teyit 'hayır' olan satırlar ürün sayfasında doğrulanmadı; sipariş öncesi kontrol et.",
              "Kargo eşikleri ve ücretleri mağazaların sitesinden alındı; sepette farklıysa Özet!E sütununu düzelt."]:
        ws_src.cell(r, 1, t)
        r += 1

    wb.save(a.out)
    emit({"out": a.out, "scenario": a.scenario, "total": sc["total"], "lines": len(lines),
          "offers": off_last - 1, "stores_listed": len(sids)})


if __name__ == "__main__":
    main()
