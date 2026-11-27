#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""bom.json'u doğrula veya örnek bom.json yazdır.

Kullanım:
  python schemas.py validate bom W/bom.json
  python schemas.py example bom          # tasarım bölümü, gerekçe ve muadil alanlarıyla örnek

bom.json: {"project", "boards", "design": {summary, requirements[], assumptions[], power_budget[], notes},
           "lines": [{line_id, name, category, subsystem, qty_total, priority, search_terms[], must_match[],
                      specs{}, why, alternatives[], notes}]}
Teklif dosyalarının doğrulamasını merge_offers.py yapar.
Çıkış kodu: 0 = geçerli (uyarılar olabilir), 1 = hata
"""
from __future__ import annotations

import argparse
import sys

from bomlib import emit, read_json

PRIORITIES = {"critical", "normal", "cheap"}

EXAMPLE_BOM = {
    "project": "2 eksenli çizim robotu",
    "boards": 1,
    "design": {
        "summary": "Arduino Nano + CNC shield yerine 2× A4988, 2× NEMA17 kayış tahrik, SG90 kalem servosu, 12 V 3 A adaptör",
        "requirements": ["A4 çizim alanı", "USB'den G-code", "masaüstü, prizden beslenir"],
        "assumptions": ["kullanıcı lehim yapabiliyor", "mekanik parçalar 3D yazıcıyla basılacak"],
        "power_budget": [
            {"load": "2× NEMA17 (sürücüde 1,2 A/faz)", "v": 12, "a_peak": 2.4, "a_avg": 1.2},
            {"load": "Arduino Nano + SG90", "v": 5, "a_peak": 0.8, "a_avg": 0.2},
        ],
        "notes": "12 V adaptör 3 A ≥ 1,3 × (2,4 + 0,8×5/12 A) koşulunu sağlıyor; 5 V hattı için LM2596 buck.",
    },
    "lines": [
        {"line_id": "L01", "name": "Step motor NEMA17 40 mm 1.7 A", "category": "motor", "subsystem": "sürüş",
         "qty_total": 2, "priority": "critical", "search_terms": ["nema17", "17hs4401", "nema 17 step motor"],
         "specs": {"govde": "40 mm", "akim": "1.7 A", "kablo": "dahil"}, "must_match": ["nema ?17|17hs"],
         "why": "kayışlı eksen için ~0,3 Nm yeterli; 40 mm gövde 0,42 Nm verir ve her mağazada var",
         "alternatives": ["NEMA17 48 mm 2 A (daha güçlü, daha pahalı)"]},
        {"line_id": "L02", "name": "A4988 step motor sürücü", "category": "driver", "subsystem": "sürüş",
         "qty_total": 3, "priority": "critical", "search_terms": ["a4988"], "specs": {"akim": "≥ 1.2 A"},
         "must_match": ["a4988"], "why": "1,2 A/faz için yeterli, ucuz ve yaygın; 2 + 1 yedek",
         "alternatives": ["TMC2209 (sessiz, daha pahalı)", "DRV8825"]},
        {"line_id": "L03", "name": "Direnç 10k 1/4W", "category": "passive", "subsystem": "kontrol",
         "qty_total": 10, "priority": "cheap", "search_terms": ["10k direnç", "10k 1/4w"],
         "specs": {"deger": "10k", "guc": "1/4W", "kilif": "THT"}, "must_match": ["(?<![0-9.])10 ?k"],
         "why": "limit switch pull-up'ları"},
        {"line_id": "L04", "name": "GT2 kayış 6 mm", "category": "mechanical", "subsystem": "sürüş", "unit": "m",
         "qty_total": 3, "priority": "normal", "search_terms": ["gt2 kayış"], "specs": {"genislik": "6 mm"},
         "must_match": ["gt2"], "why": "2 eksen için ~2,6 m + pay; metreyle satılır (unit m)"},
    ],
}


def validate_bom(bom: dict) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    if not isinstance(bom.get("lines"), list) or not bom["lines"]:
        return ["bom: 'lines' boş olmayan bir liste olmalı"], warns
    if not isinstance(bom.get("boards", 1), int) or bom.get("boards", 1) < 1:
        errs.append("bom: 'boards' >= 1 tamsayı olmalı")
    design = bom.get("design")
    if not isinstance(design, dict) or not design.get("summary"):
        warns.append("bom: 'design.summary' yok; tasarım özeti (blok diyagram, ana seçimler) Excel'de gösterilir")
    elif not design.get("power_budget"):
        warns.append("bom: 'design.power_budget' yok; güç kaynağı seçimi hesapla gerekçelendirilmeli")
    seen = set()
    for i, ln in enumerate(bom["lines"]):
        where = f"lines[{i}] ({ln.get('line_id', '?')})"
        for k in ("line_id", "name", "category"):
            if not isinstance(ln.get(k), str) or not ln.get(k).strip():
                errs.append(f"{where}: '{k}' boş olmayan metin olmalı")
        if ln.get("line_id") in seen:
            errs.append(f"{where}: line_id tekrar ediyor")
        seen.add(ln.get("line_id"))
        if ln.get("unit", "adet") not in ("adet", "m", "cm", "g", "kg", "paket"):
            warns.append(f"{where}: 'unit' alışılmadık ({ln.get('unit')}); adet/m/g/kg kullan")
        if not isinstance(ln.get("qty_total"), int) or ln["qty_total"] < 1:
            errs.append(f"{where}: 'qty_total' >= 1 tamsayı olmalı (kart sayısı ve yedek dahil)")
        if ln.get("priority") not in PRIORITIES:
            errs.append(f"{where}: 'priority' {sorted(PRIORITIES)} içinden olmalı")
        st = ln.get("search_terms")
        if not isinstance(st, list) or not st or not all(isinstance(x, str) and x.strip() for x in st):
            errs.append(f"{where}: 'search_terms' en az bir arama ifadesi içermeli")
        elif len(st[0].split()) > 3:
            warns.append(f"{where}: ilk arama terimi '{st[0]}' uzun; mağaza aramaları 1-2 kelimede daha iyi sonuç verir")
        if "must_match" in ln and not isinstance(ln["must_match"], list):
            errs.append(f"{where}: 'must_match' liste olmalı (regex parçaları)")
        if not ln.get("why"):
            warns.append(f"{where}: 'why' (seçim gerekçesi) yok")
        if ln.get("priority") == "critical" and not ln.get("alternatives"):
            warns.append(f"{where}: kritik kalemde 'alternatives' (muadil) yok; bulunamazsa geçilecek parça olmaz")
    return errs, warns


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("kind", choices=["bom"])
    v.add_argument("path")
    e = sub.add_parser("example")
    e.add_argument("kind", choices=["bom"])
    a = ap.parse_args()
    if a.cmd == "example":
        emit(EXAMPLE_BOM)
        return
    errs, warns = validate_bom(read_json(a.path))
    for w in warns:
        print("UYARI:", w)
    if errs:
        for x in errs:
            print("HATA:", x)
        sys.exit(1)
    print("OK: bom geçerli")


if __name__ == "__main__":
    main()
