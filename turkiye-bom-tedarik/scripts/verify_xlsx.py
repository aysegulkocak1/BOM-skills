#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""build_xlsx.py çıktısını doğrula.

Kontroller:
  1. Beklenen sayfalar var, formüller yalnızca var olan sayfalara başvuruyor.
  2. Sepet'teki her (kalem, mağaza) anahtarı Teklifler'de var (yoksa Excel 'teklif yok' gösterir).
  3. Sepet + Özet formüllerinin mantığı Python'da yeniden hesaplanır; genel toplam optimizer
     sonucuyla (Özet'teki statik değer) kuruşu kuruşuna eşleşmeli.
  4. Her Sepet satırında ürün linki var.
  5. LibreOffice (soffice) kuruluysa dosya yeniden hesaplatılır ve #REF!/#NAME?/#VALUE! aranır.
Çıkış kodu: 0 = sorun yok, 1 = hata var (stdout'ta liste).
Örnek: uv run scripts/verify_xlsx.py BOM_sepet.xlsx
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook

from bomlib import emit

SHEETS = ["Özet", "Tasarım", "Sepet", "Teklifler", "Senaryolar", "Alternatifler", "Kaynaklar"]
REF_RE = re.compile(r"(?:'([^']+)'|([A-Za-zÇĞİÖŞÜçğıöşü]+))!")


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(2)
    path = sys.argv[1]
    wb = load_workbook(path)
    errs, info = [], {}
    missing = [s for s in SHEETS if s not in wb.sheetnames]
    if missing:
        errs.append(f"eksik sayfa: {missing}")
        emit({"ok": False, "errors": errs})
        sys.exit(1)

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    for m in REF_RE.finditer(c.value):
                        name = m.group(1) or m.group(2)
                        if name not in wb.sheetnames:
                            errs.append(f"{ws.title}!{c.coordinate}: bilinmeyen sayfa '{name}'")

    off = wb["Teklifler"]
    offers = {}
    for r in range(2, off.max_row + 1):
        key = off.cell(r, 1).value
        if key:
            offers[key] = (off.cell(r, 5).value, off.cell(r, 6).value)

    cart = wb["Sepet"]
    per_store, rows, no_link = {}, 0, []
    for r in range(2, cart.max_row + 1):
        lid, qty, sid = cart.cell(r, 1).value, cart.cell(r, 3).value, cart.cell(r, 4).value
        if not lid or not isinstance(qty, int):
            continue
        rows += 1
        if not sid:
            continue
        key = f"{lid}|{sid}"
        if key not in offers:
            errs.append(f"Sepet satır {r}: '{key}' Teklifler'de yok")
            continue
        price, pack = offers[key]
        per_store[sid] = per_store.get(sid, 0) + price * math.ceil(qty / pack)
        if not cart.cell(r, 10).hyperlink:
            no_link.append(lid)
    if no_link:
        errs.append(f"linksiz Sepet satırları: {no_link}")

    summ = wb["Özet"]
    total, static_total, r = 0.0, None, 5
    while summ.cell(r, 1).value and summ.cell(r, 1).value != "GENEL TOPLAM":
        sid, thr, fee = summ.cell(r, 1).value, summ.cell(r, 3).value, summ.cell(r, 5).value or 0
        sub = per_store.get(sid, 0)
        ship = 0 if sub == 0 or (thr and sub >= thr) else fee
        total += sub + ship
        r += 1
    for rr in range(r, r + 5):
        if str(summ.cell(rr, 1).value or "").startswith("Optimizer sonucu"):
            static_total = summ.cell(rr, 8).value
    info["recomputed_total"] = round(total, 2)
    info["optimizer_total"] = static_total
    if static_total is None:
        errs.append("Özet'te optimizer sonucu satırı bulunamadı")
    elif abs(total - static_total) > 0.01:
        errs.append(f"formül mantığıyla hesaplanan toplam {total:.2f} ≠ optimizer {static_total:.2f}")
    info["cart_rows"] = rows
    info["stores_in_cart"] = sorted(per_store)

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx", "--outdir", td, path],
                           capture_output=True, timeout=120)
            out = Path(td) / Path(path).name
            if out.exists():
                wb2 = load_workbook(out, data_only=True)
                bad = [f"{ws.title}!{c.coordinate}={c.value}" for ws in wb2.worksheets for row in ws.iter_rows()
                       for c in row if isinstance(c.value, str) and c.value.startswith("#")]
                if bad:
                    errs.append(f"LibreOffice hesaplamasında hata değerleri: {bad[:10]}")
                info["libreoffice_recalc"] = "ok" if not bad else "hata"
    else:
        info["libreoffice_recalc"] = "atlandı (soffice yok)"

    emit({"ok": not errs, "errors": errs, **info})
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
