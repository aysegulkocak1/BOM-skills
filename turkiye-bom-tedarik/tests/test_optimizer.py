"""Optimizer testleri: MILP sonucu kaba kuvvetle aynı olmalı; uçtan uca çevrimdışı akış.

Çalıştır: uv run --with pytest --with beautifulsoup4 --with pyyaml --with scipy --with openpyxl pytest tests/
"""
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import optimize_cart as oc  # noqa: E402


def offer(cost):
    return {"line_cost": cost, "cand_id": "c", "title": "t", "url": "u", "pack_qty": 1, "packs": 1,
            "price_incl_vat": cost, "in_stock": True, "match_class": "exact"}


def random_instance(seed, n_lines=6, n_stores=4):
    rnd = random.Random(seed)
    lines = [f"L{i}" for i in range(n_lines)]
    sids = [f"s{j}" for j in range(n_stores)]
    best = {}
    for i in lines:
        for s in sids:
            if rnd.random() < 0.75:
                best[(i, s)] = offer(round(rnd.uniform(20, 900), 2))
        if not any((i, s) in best for s in sids):
            best[(i, sids[0])] = offer(100.0)
    sp = {s: {"fee": rnd.choice([60, 90, 120]), "fee_assumed": False,
              "threshold": rnd.choice([None, 500, 1000, 1500])} for s in sids}
    return lines, sids, best, sp


@pytest.mark.parametrize("seed", range(40))
def test_milp_matches_brute_force(seed):
    lines, sids, best, sp = random_instance(seed)
    m = oc.Model(lines, sids, best, sp, {})
    x = m.solve()
    milp_total = m.decode(x, {i: {"name": i, "qty_total": 1} for i in lines})["total"]
    bf_total, _ = oc.brute_force(lines, sids, best, sp)
    assert milp_total == pytest.approx(bf_total, abs=0.02)


def test_threshold_beats_cheapest_each():
    """Kullanıcıya anlattığımız örnek: her şeyi tek mağazadan almak eşiği geçtiği için daha ucuz."""
    lines, sids = ["motor", "nano", "surucu"], ["robo90", "direnc"]
    cost = {("motor", "robo90"): 1000, ("motor", "direnc"): 1100, ("nano", "robo90"): 300,
            ("nano", "direnc"): 250, ("surucu", "robo90"): 200, ("surucu", "direnc"): 180}
    best = {k: offer(v) for k, v in cost.items()}
    sp = {s: {"fee": 100, "fee_assumed": False, "threshold": 1500} for s in sids}
    m = oc.Model(lines, sids, best, sp, {})
    res = m.decode(m.solve(), {i: {"name": i, "qty_total": 1} for i in lines})
    assert res["total"] == 1500 and [s["store_id"] for s in res["stores"]] == ["robo90"]
    assert oc.baselines(lines, sids, best, sp)["cheapest_each"]["total"] == 1630


def run(script, *args):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True,
                       encoding="utf-8", cwd=ROOT)
    assert r.returncode == 0, f"{script} başarısız:\n{r.stdout}\n{r.stderr}"
    return json.loads(r.stdout) if r.stdout.strip().startswith("{") else r.stdout


def agent_offer(store_url, path, title, price, match="exact", **kw):
    return {"store": store_url.split("//")[1], "url": store_url + path, "title": title, "price": price,
            "match": match, "reason": "test", "seen_via": "chrome", "verified": True, "checked_at": "2026-11-25", **kw}


def test_end_to_end_agent_offers(tmp_path):
    """Ajan teklif dosyaları -> merge_offers -> optimize_cart -> build_xlsx -> verify_xlsx."""
    bom = {"project": "test robotu", "boards": 1,
           "design": {"summary": "test", "power_budget": [{"load": "motor", "v": 12, "a_peak": 2}]},
           "lines": [
               {"line_id": "L01", "name": "NEMA17", "category": "motor", "qty_total": 2, "priority": "critical",
                "search_terms": ["nema17"], "why": "t", "alternatives": ["x"]},
               {"line_id": "L02", "name": "A4988", "category": "driver", "qty_total": 3, "priority": "critical",
                "search_terms": ["a4988"], "why": "t", "alternatives": ["x"]},
               {"line_id": "L03", "name": "10k direnç", "category": "passive", "qty_total": 20,
                "priority": "cheap", "search_terms": ["10k direnç"], "why": "t"}]}
    od = tmp_path / "offers"
    od.mkdir()
    (tmp_path / "bom.json").write_text(json.dumps(bom), encoding="utf-8")
    R90, EP, YENI = "https://www.robo90.com", "https://www.elektronikport.com", "https://www.yenimagaza.com.tr"
    files = {
        "L01": {"line_id": "L01", "searched": ["known: robo90, elektronikport", "web: 'nema17 fiyat'"], "offers": [
            agent_offer(R90, "/nema17", "NEMA17 Step Motor 17HS4401", 520.0, in_stock=True, stock_qty=10),
            agent_offer(EP, "/urun/n17", "Nema 17 Step Motor 40mm", "400,00", vat_included=False, in_stock=True),
            agent_offer(YENI, "/n17", "NEMA17 34mm", 300.0, match="caveat", in_stock=True),
            {**agent_offer(R90, "/x", "snippet", 1.0), "seen_via": "search_snippet"}],
            "stores": [{"url": YENI, "name": "Yeni Mağaza", "free_ship_threshold": 1000, "shipping_fee": 90,
                        "source": "sepet sayfası"}]},
        "L02": {"line_id": "L02", "searched": ["known"], "offers": [
            agent_offer(R90, "/a4988", "A4988 Sürücü", 95.0, in_stock=True),
            agent_offer(EP, "/urun/a", "A4988 Step Motor Sürücü", 70.0, vat_included=False, in_stock=True),
            agent_offer(YENI, "/a4988", "A4988 (USD)", 1.5, currency="USD", in_stock=True)]},
        "L03": {"line_id": "L03", "searched": ["known"], "offers": [
            agent_offer(R90, "/10k", "10'lu Paket 10K Direnç", 12.0, in_stock=True),
            agent_offer(EP, "/urun/10k", "10K 1/4W Direnç", 0.5, vat_included=True, pack_qty=1, in_stock=False)]},
    }
    for k, v in files.items():
        (od / f"{k}.json").write_text(json.dumps(v), encoding="utf-8")

    t = str(tmp_path)
    run("schemas.py", "validate", "bom", f"{t}/bom.json")
    m = run("merge_offers.py", "--bom", f"{t}/bom.json", "--offers-dir", f"{t}/offers", "--out", f"{t}/offers.json",
            "--fx", "USD=50")
    assert m["dropped"]["yalnızca arama özeti"] == 1 and m["lines_without_offers"] == []
    od_ = json.loads((tmp_path / "offers.json").read_text(encoding="utf-8"))
    by = {(o["line_id"], o["store_id"]): o for o in od_["offers"]}
    assert by[("L01", "elektronikport.com")]["price_incl_vat"] == 480.0       # "400,00" + KDV
    assert by[("L02", "yenimagaza.com.tr")]["price_incl_vat"] == 75.0          # 1,5 USD x 50
    assert by[("L03", "robo90.com")]["pack_qty"] == 10                         # başlıktan
    st = od_["stores"]
    assert st["yenimagaza.com.tr"]["shipping_fee"] == 90 and st["yenimagaza.com.tr"]["free_ship_threshold"] == 1000
    assert st["robo90.com"]["shipping_fee"] == 100                              # known_stores.yaml'dan
    assert any("yeni mağaza" in w for w in m["warnings"])

    opt = run("optimize_cart.py", "--bom", f"{t}/bom.json", "--offers", f"{t}/offers.json", "--out", f"{t}/plan.json")
    plan = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    assert opt["total"] == plan["scenarios"][0]["total"]
    assert opt["total"] <= plan["baselines"]["cheapest_each"]["total"]
    assert plan["caveats"] and plan["caveats"][0]["store_id"] == "yenimagaza.com.tr"
    # stokta olmayan teklif kullanılmamalı
    assert not any(a["store_id"] == "elektronikport.com" and a["line_id"] == "L03"
                   for a in plan["scenarios"][0]["assignment"])
    run("build_xlsx.py", "--plan", f"{t}/plan.json", "--out", f"{t}/out.xlsx")
    v = run("verify_xlsx.py", f"{t}/out.xlsx")
    assert v["ok"] and v["recomputed_total"] == pytest.approx(opt["total"], abs=0.01)


def test_merge_rejects_bad_offer(tmp_path):
    (tmp_path / "offers").mkdir()
    (tmp_path / "bom.json").write_text(json.dumps({"project": "x", "lines": [
        {"line_id": "L01", "name": "x", "category": "c", "qty_total": 1, "priority": "normal",
         "search_terms": ["x"]}]}), encoding="utf-8")
    (tmp_path / "offers" / "L01.json").write_text(json.dumps({"line_id": "L01", "offers": [
        {"store": "a", "url": "robotistan.com/x", "title": "x", "price": 10, "match": "maybe"}]}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "merge_offers.py"), "--bom", str(tmp_path / "bom.json"),
                        "--offers-dir", str(tmp_path / "offers"), "--out", str(tmp_path / "o.json")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "url" in r.stdout
