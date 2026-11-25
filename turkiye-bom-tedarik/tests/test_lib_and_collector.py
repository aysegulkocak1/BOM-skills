"""bomlib yardımcıları ve isteğe bağlı Chrome yardımcısı (assets/collector.js) testleri.

collector.js testleri, 2026-11-25 canlı Chrome testlerinde kaydedilmiş gerçek mağaza sayfalarında çalışır
(tests/fixtures). Node + linkedom yoksa atlanır:  cd tests/js && npm install
Çalıştır: uv run --no-project --with pytest --with pyyaml --with scipy --with openpyxl python -m pytest tests/ -q
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bomlib  # noqa: E402

FX = ROOT / "tests" / "fixtures"
JS_DIR = ROOT / "tests" / "js"


# ------------------------------------------------------------ bomlib
@pytest.mark.parametrize("s,v", [("1.234,56", 1234.56), ("2,542.57", 2542.57), ("338.50", 338.5), ("2.540", 2540),
                                 ("1,234", 1234), ("99,9", 99.9), ("12", 12), ("1.234,56 TL", 1234.56),
                                 ("₺ 66,95", 66.95), (149, 149.0)])
def test_number_formats(s, v):
    assert bomlib.parse_tr_number(s) == v


@pytest.mark.parametrize("text,expected", [
    ("1.234,56 TL", [1234.56]), ("247,18 TL + KDV", [247.18]), ("₺ 99,90", [99.9]),
    ("(Orijinal)6.195,16 ₺Sepete Ekle", [6195.16]), ("56,29 USD + KDV", []), ("Fiyat Sorunuz", []),
])
def test_find_prices(text, expected):
    assert bomlib.find_prices(text) == expected


@pytest.mark.parametrize("title,qty,conf", [
    ("10'lu Paket 1/4W 10K Direnç", 10, "high"), ("100 Adet 10K Direnç", 100, "high"),
    ("40'lı Erkek Header 2.54mm", 1, "default"), ("8'li Röle Kartı 5V", 1, "default"),
    ("4 Kanal 5V Röle Modülü", 1, "default"), ("NEMA17 Step Motor 1.7A", 1, "default"),
])
def test_pack_qty(title, qty, conf):
    r = bomlib.parse_pack_qty(title)
    assert (r["pack_qty"], r["confidence"]) == (qty, conf)


def test_vat_and_store_id():
    assert bomlib.to_incl_vat(100, False) == 120.0 and bomlib.to_incl_vat(100, True) == 100.0
    assert bomlib.store_id_from_url("https://www.robotistan.com/nema17?x=1") == "robotistan.com"
    assert bomlib.store_id_from_url("market.samm.com") == "market.samm.com"


def test_known_stores_loads_and_has_learned_fees():
    k = bomlib.load_known_stores()
    assert len(k["stores"]) >= 45
    assert k["stores"]["robotistan.com"]["shipping_fee"] == 149
    assert k["defaults"]["shipping_fee_assumed"] > 0


# ------------------------------------------------------------ collector.js (gerçek sayfalar)
_HAS_NODE = shutil.which("node") and (JS_DIR / "node_modules" / "linkedom").exists()
needs_node = pytest.mark.skipif(not _HAS_NODE, reason="node + linkedom yok (cd tests/js && npm install)")

# (fixture, sayfa adresi, KDV varsayılanı, en az ürün, (başlık, fiyat, kdv) örnek kontrolü)
PAGES = [
    ("tsoft_robotistan", "https://www.robotistan.com/arama", True, 5, ("Orijinal Arduino® Nano", 1668.61, True)),
    ("tsoft_motorobit", "https://www.motorobit.com/arama", True, 5, None),
    ("ideasoft_elektronikport", "https://www.elektronikport.com/arama/x", None, 5,
     ("Arduino Nano Klon FT232RL", 247.18, False)),           # "247,18 TL + KDV"
    ("qukasoft_roboshop", "https://www.roboshop.com.tr/arama", True, 5,
     ("Arduino Nano Klon USB Chip CH340", 303.81, True)),       # indirimli fiyat, liste fiyatı değil
    ("rendered_ikas_samm", "https://market.samm.com/search", True, 30,
     ("Raspberry Pi 10.1'' Dokunmatik Ekran 2 (Orijinal)", 6195.16, True)),   # "6.195,16 ₺Sepete Ekle"
    ("rendered_ikas_robocombo", "https://robocombo.com/search", True, 15, None),  # "₺ 2,542.57" (EN biçim)
    ("rendered_woo_hobidevre", "https://hobidevre.com/", None, 1,
     ("Arduino Nano Sensör Shield", 144.0, None)),             # "144,00 <small>TL</small>"
    ("rendered_platinmarket_komponentci", "https://www.komponentci.net/arama", True, 15, None),
    ("rendered_ticimax_robodunya", "https://www.robodunya.com/Arama", None, 5,
     ("Arduino Nano Sensor Shield", 66.95, False)),            # "₺66,95 + KDV"
    ("rendered_ticimax_filamentdepom", "https://www.filamentdepom.com/Arama", None, 30, None),  # kategori linki önce
    ("rendered_n11", "https://www.n11.com/arama", True, 10, None),
]


def read_page(name, url, vat):
    r = subprocess.run(["node", str(JS_DIR / "read_page.mjs"), str(ROOT / "assets" / "collector.js"),
                        str(FX / f"{name}.html"), url, json.dumps(vat)],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
@pytest.mark.parametrize("name,url,vat,min_n,probe", PAGES)
def test_collector_read_page(name, url, vat, min_n, probe):
    items = read_page(name, url, vat)
    assert len(items) >= min_n
    assert len({i["u"] for i in items}) == len(items)                     # hepsi tek URL'ye çökmemeli
    assert all(i["p"] > 1 and len(i["t"]) >= 5 and "{" not in i["t"] and i["t"].lower() != "image" for i in items)
    if probe:
        t, p, v = probe
        hit = [i for i in items if i["t"] == t]
        assert hit and hit[0]["p"] == p and hit[0]["v"] is v


@needs_node
def test_collector_concatenated_title_and_price():
    # "STM32F401CCU6" + "413,20 ₺" bitişik metin düğümleri 6413,20 olarak okunmamalı
    items = read_page("rendered_ikas_samm", "https://market.samm.com/search", True)
    stm = [i for i in items if i["t"].startswith("STM32F401CCU")]
    assert stm and stm[0]["p"] == 413.2


@needs_node
@pytest.mark.parametrize("txt,fee", [
    ("Sepetim\nSepet Toplamı\n:\n22,21 TL\nKargo Ücreti\n:\n149,00 TL\nGenel Toplam\n:\n171,21 TL\n"
     "Kargoyu Ücretsiz Yapan Ürünler\n1.500 TL ve Üzeri Siparişlerde Ücretsiz Kargo", 149.0),
    ("Ara Toplam\n240,00 TL\nKargo Ücreti\n89,90 TL\n1.500 TL üzeri ücretsiz kargo", 89.9),
    ("Kargonuzun bedava olması için 1.473 TL daha ürün ekleyin.\nKargo 119,00 TL", 119.0),
    ("Sepet Toplamı 32,86 TL\nAynı Gün Kargo\nÜcretsiz Kargo\n2000 TL ve üzeri kargo bedava", None),
])
def test_cart_shipping_reader(txt, fee):
    f = FX / "_cart_tmp.txt"
    f.write_text(txt, encoding="utf-8")
    try:
        r = subprocess.run(["node", str(JS_DIR / "cart_text.mjs"), str(ROOT / "assets" / "collector.js"), str(f)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        f.unlink()
    assert r.returncode == 0, r.stderr
    hits = json.loads(r.stdout)["hits"]
    assert (hits[0]["fee"] if hits else None) == fee
