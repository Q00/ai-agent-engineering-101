"""python ops/test_demand_signal.py — no network, no model."""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demand_signal as ds  # noqa: E402

NOW = time.time()
OURS = ds.SHOP_URL


def settle(sku, shop, age_h, amount=5000, grade="B", buyer="b-1"):
    return {"kind": "settle", "ts": NOW - age_h * 3600,
            "data": {"sku": sku, "name": f"{sku} 상품", "shop": shop, "amount": amount, "grade": grade, "buyer": buyer}}


def supply(sku, age_h, total=3000, qty=1, shop="x"):
    return {"kind": "supply", "ts": NOW - age_h * 3600, "data": {"sku": sku, "qty": qty, "total": total, "storage": 0, "shop": shop}}


def test_poisson_quantile():
    assert ds.poisson_quantile(0, 0.9) == 0
    assert ds.poisson_quantile(1.0, 0.5) == 1          # P(0)=0.37 < 0.5 <= P(<=1)=0.74
    assert ds.poisson_quantile(1.0, 0.95) == 3
    assert ds.poisson_quantile(50, 0.99) == ds.CAP


def test_more_market_demand_more_stock():
    ledger = [settle("A", "other", h / 10, buyer=f"b{h}") for h in range(200)] + [supply("A", 1)]
    ledger += [settle("B", "other", 20)] + [supply("B", 1)]
    out = ds.compute(NOW, ledger, cache={}, visit_share=0.2)
    t = {r["sku"]: r["target"] for r in out["rows"]}
    assert t["A"] > t["B"], t


def test_no_margin_no_stock():
    ledger = [settle("A", "other", h / 10, amount=3000) for h in range(100)] + [supply("A", 1, total=3000)]
    out = ds.compute(NOW, ledger, cache={}, visit_share=0.5)
    assert out["rows"][0]["target"] == 0


def test_receipt_goods_grade_cap_and_own_order_charges():
    ledger = [settle("A", "other", 1, amount=2901) for _ in range(100)]
    other = supply("A", 1, total=5126, qty=2)
    other["data"]["storage"] = 1250
    own = supply("X", 2, shop=ds.SHOP_NAME)
    own["data"]["storage"] = 35
    row = ds.compute(NOW, ledger + [other, own], cache={}, visit_share=0.5)["rows"][0]
    cap = int(2901 * 0.98)
    assert row["unit_cost"] == 2563, row
    assert row["single_unit_margin"] == cap - cap // 100 - 210 - 2563 - 420, row
    assert row["target"] == 0, row


def test_sunk_storage_does_not_zero_out_profitable_targets():
    ledger = [settle("G08f8a849", "other", h / 20, amount=14700, buyer=f"b{h}") for h in range(100)]
    ledger += [supply("G08f8a849", 1, total=11039, qty=1)]
    own = supply("Ge7c7a1f6", 2, total=15000, qty=1, shop=ds.SHOP_NAME)
    own["data"]["storage"] = 25303
    out = ds.compute(NOW, ledger + [own], cache={}, visit_share=0.05)
    assert out["estimated_storage_per_order"] == 25303, out
    row = next(r for r in out["rows"] if r["sku"] == "G08f8a849")
    assert row["order_cost"] == 420, row
    assert row["net_margin"] > 0 and row["target"] >= 1, row


def test_a_viable_bundle_pays_one_network_fee_and_uses_the_chain_rate():
    # Marginal value is 160 per unit; fee 420 makes the three-unit lot viable.
    ledger = [settle("A", OURS, 1, amount=2000) for _ in range(100)] + [supply("A", 1, total=1551)]
    row = ds.compute(NOW, ledger, cache={}, market_fee_bps=200, network_fee=420)["rows"][0]
    assert row["single_unit_margin"] == -260, row
    assert row["net_margin"] == 20 and row["target"] >= 3, row


def test_grade_evidence_does_not_pool_an_unverified_a_or_ignore_a_priced_c():
    ledger = [settle("A", "other", 1, grade="A", amount=30000)] * 2
    ledger += [settle("A", "other", 1, grade="C", amount=1200)] * 3
    ledger += [supply("A", 1, total=1000)]
    row = ds.compute(NOW, ledger, cache={})["rows"][0]
    assert row["single_unit_margin"] == 1176 - 11 - 210 - 1000 - 420, row


def test_recent_listed_target_limits_the_estimate_for_its_own_grade_only():
    ledger = [settle("A", OURS, 1) for _ in range(20)] + [supply("A", 1)]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "targets.json"
        path.write_text(json.dumps({"at": time.strftime("%F %H:%M", time.localtime(NOW)), "targets": [
            {"sku": "A", "grade": "B", "target": 3200}, {"sku": "A", "grade": "A", "target": 7000}]}))
        targets = ds.listed_targets(path, NOW)
        assert not ds.listed_targets(path, NOW + 3700)
    row = ds.compute(NOW, ledger, cache={}, sale_targets=targets)["rows"][0]
    assert row["expected_sale_price"] == 3200 and row["target"] == 0, row


def test_visit_share_uncensors_sales():
    ledger = [settle("A", "other", h / 10) for h in range(100)] + [supply("A", 1)]
    lo = ds.compute(NOW, ledger, cache={}, visit_share=0.0)["rows"][0]["lam"]
    hi = ds.compute(NOW, ledger, cache={}, visit_share=0.1)["rows"][0]["lam"]
    assert hi > lo


def test_forum_unmet_raises_demand():
    ledger = [settle("A", "other", h) for h in range(10)] + [supply("A", 1)]
    cache = {i: {"id": i, "ts": NOW - 60, "author": f"u{i}", "items": [{"item": "A 상품", "outcome": "out_of_stock"}]}
             for i in range(5)}
    base = ds.compute(NOW, ledger, cache={}, visit_share=0.1)["rows"][0]
    more = ds.compute(NOW, ledger, cache=cache, visit_share=0.1)["rows"][0]
    assert more["forum_unmet_6h"] == 5 and more["lam"] > base["lam"]


def test_regular_due_adds_demand():
    ledger = [settle("A", "other", 30, buyer="r"), settle("A", "other", 6, buyer="r"), supply("A", 1)]
    last = time.strftime("%m-%d %H:%M", time.localtime(NOW - 23 * 3600))
    prof = {"buyers": {"r": {"tier": "regular", "last_bought": last, "skus": ["A"]}}}
    r = ds.compute(NOW, ledger, profiles=prof, cache={}, visit_share=0.0)["rows"][0]
    assert r["regulars_due"] == 0.5, r


def test_rule_fallback():
    got = ds.rule_items("반찬천국에서 쌈채소는 재고가 없다 해서 못 샀어요")
    assert {"item": "쌈채소", "shop": None, "outcome": "out_of_stock"} in got
    assert ds.rule_items("결제서 글자를 옮기지 마세요") == []


def test_food_overage_excludes_goods_storage_and_min_share_applies():
    ledger = [settle("F", "other", h / 10, amount=10000) for h in range(40)] + [supply("F", 1, total=6000)]
    ledger += [settle("G", "other", h / 10, amount=10000) for h in range(40)] + [supply("G", 1, total=6000)]
    cat = [{"sku": "F", "name": "식품 테스트", "kind": "food"}, {"sku": "G", "name": "생활용품 테스트", "kind": "goods"}]
    out = ds.compute(NOW, ledger, catalog=cat, cache={}, visit_share=0.0)
    assert out["our_share"] >= ds.MIN_TARGET_SHARE, out["our_share"]
    rows = {r["sku"]: r for r in out["rows"]}
    assert rows["F"]["overage_cost"] < rows["G"]["overage_cost"], rows


def test_detergent_does_not_match_breath_candy():
    ledger = [settle("G656204bf", "other", 1, amount=9000), supply("G656204bf", 1, total=5000)]
    cat = [{"sku": "G656204bf", "name": "이클립스 페퍼민트향 금연사탕 입냄세제거 캔디", "kind": "food"}]
    cache = {1: {"id": 1, "ts": NOW - 60, "author": "b1", "text": "세탁세제 찾고 있어요",
                 "items": [{"item": "세제", "outcome": "looking"}]}}
    row = ds.compute(NOW, ledger, catalog=cat, cache=cache, visit_share=0.1)["rows"][0]
    assert row["forum_unmet_6h"] == 0, row


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
