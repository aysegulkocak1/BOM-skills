"""Ortak yardımcılar: JSON G/Ç, bilinen mağaza notları, TR fiyat/KDV/kur, paket adedi, mağaza kimliği.

Fiyat araştırmasını ajanlar yapar (references/price-research.md); scriptler yalnızca ajanların
çıktısını birleştirir, sepeti optimize eder ve Excel üretir. Bu modül yalnızca stdlib (+ pyyaml) kullanır.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

SKILL_DIR = Path(__file__).resolve().parent.parent
KNOWN_STORES_FILE = SKILL_DIR / "assets" / "known_stores.yaml"

# ---------------------------------------------------------------- G/Ç


def log(*a):
    print(*a, file=sys.stderr)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def emit(data):
    """JSON'u stdout'a UTF-8 olarak yaz (Windows konsol kod sayfasından bağımsız)."""
    sys.stdout.buffer.write(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    sys.stdout.buffer.write(b"\n")


# ---------------------------------------------------------------- mağaza kimliği ve notlar


def store_id_from_url(url: str) -> str:
    """https://www.robotistan.com/x -> robotistan.com  (mağaza kimliği = alan adı)."""
    host = urlsplit(url if "://" in url else "https://" + url).netloc.lower()
    return host.removeprefix("www.").split(":")[0]


def load_known_stores(path: str | Path | None = None) -> dict:
    """assets/known_stores.yaml -> {"defaults": {...}, "stores": {domain: {...}}}.
    Bu dosya bir SINIR değildir; ajanların daha önce öğrendiği mağaza bilgileridir."""
    import yaml

    p = Path(path or KNOWN_STORES_FILE)
    if not p.exists():
        return {"defaults": {}, "stores": {}}
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    stores = {}
    for s in raw.get("stores", []):
        sid = store_id_from_url(s["url"])
        stores[sid] = dict(s, id=sid)
    return {"defaults": raw.get("defaults", {}), "stores": stores}


def strip_query(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


# ---------------------------------------------------------------- fiyat, KDV, kur

_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(rf"(?:(?P<a>{_NUM})\s*(?:₺|(?:TL|TRY)(?![a-zçğıöşü])))|(?:(?:₺|TL)\s*(?P<b>{_NUM}))",
                      re.IGNORECASE)


def parse_tr_number(s) -> float | None:
    """TR (1.234,56) ve EN (2,542.57) biçimli sayıyı çöz; sayı verilirse olduğu gibi döner."""
    if isinstance(s, (int, float)):
        return float(s)
    s = re.sub(r"[\s ₺]|TL|TRY", "", str(s or ""), flags=re.I)
    if not s:
        return None
    lc, ld = s.rfind(","), s.rfind(".")
    if lc >= 0 and ld >= 0:
        s = s.replace(".", "").replace(",", ".") if lc > ld else s.replace(",", "")
    elif lc >= 0:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+", s) else s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def find_prices(text: str) -> list[float]:
    return [v for m in PRICE_RE.finditer(text or "")
            if (v := parse_tr_number(m.group("a") or m.group("b"))) and v > 0]


def to_incl_vat(price: float, vat_included, vat_rate: float = 0.20) -> float:
    return round(price * (1 + vat_rate), 2) if vat_included is False else round(price, 2)


def tcmb_rates() -> dict:
    """TCMB günlük kurları (döviz satış). Ağ yoksa boş sözlük; o zaman --fx ile verilmeli."""
    import urllib.request
    import xml.etree.ElementTree as ET
    try:
        with urllib.request.urlopen("https://www.tcmb.gov.tr/kurlar/today.xml", timeout=15) as r:
            root = ET.fromstring(r.read())
        return {c.get("CurrencyCode"): float(c.findtext("ForexSelling"))
                for c in root.findall("Currency")
                if c.get("CurrencyCode") in ("USD", "EUR") and c.findtext("ForexSelling")}
    except Exception as e:  # ağ kapalı (claude.ai sandbox) vb.
        log(f"TCMB kurları alınamadı ({type(e).__name__}); --fx USD=..,EUR=.. ile ver")
        return {}


# ---------------------------------------------------------------- paket adedi
# Türkçe ünlü uyumu: 10'lu, 5'li, 40'lı, 4'lü
_PACK_SUFFIX = re.compile(r"(\d+)\s*['’`]?\s*(?:l[ıiuü])\b(?:\s*(paket|set|adet|kutu))?", re.IGNORECASE)
_PACK_ADET = re.compile(r"(\d+)\s*(?:adet|pcs|ad\.|pc\b|li\s*paket)", re.IGNORECASE)
# "40'lı header", "10'lu klemens", "8'li röle kartı" -> pin/kanal sayısıdır, paket değil
_COUNT_NOUNS = re.compile(
    r"^\s*(?:erkek|di[şs]i|pin|header|klemens|kanal|r[öo]le|soket|segment|tu[şs]|dip|"
    r"ayakl[ıi]|bacakl[ıi]|y[öo]nl[üu]|hane|basamak|led\s*bar|şerit|kademe)", re.IGNORECASE)


def parse_pack_qty(title: str) -> dict:
    """Başlıktan paket adedi tahmini: {"pack_qty", "confidence": high|low|default, "evidence"}.
    Ajan pack_qty vermediğinde merge_offers.py bunu kullanır."""
    t = title or ""
    for m in _PACK_ADET.finditer(t):
        n = int(m.group(1))
        if 1 < n <= 10000:
            return {"pack_qty": n, "confidence": "high", "evidence": m.group(0)}
    for m in _PACK_SUFFIX.finditer(t):
        n = int(m.group(1))
        if m.group(2):
            return {"pack_qty": n, "confidence": "high", "evidence": m.group(0)}
        if _COUNT_NOUNS.match(t[m.end():]):
            continue
        if 1 < n <= 1000:
            return {"pack_qty": n, "confidence": "low", "evidence": m.group(0)}
    return {"pack_qty": 1, "confidence": "default", "evidence": ""}
