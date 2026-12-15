"""Unit tests for Harness 3-Pack: BDI, Top-5 Tool Router + Transitions, and Tool Quality Linter."""
import json, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_bdi, harness_tool_router, harness_tool_linter


def test_bdi_extract_and_format():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "app" / "market-control").mkdir(parents=True)
        (p / "logs").mkdir(parents=True)
        (p / "app" / "market-control" / "shop_catalog.json").write_text(json.dumps({
            "generated_at": int(time.time()), "total_skus": 2, "total_units": 3,
            "rows": [
                {"sku": "G1", "name": "시금치", "grade": "C", "group": "채소", "available_quantity": 1, "min_hours_left": 8, "sell_price": 2000},
                {"sku": "G2", "name": "크리넥스", "grade": "A", "group": "생활용품", "available_quantity": 2, "sell_price": 9000},
            ],
        }), encoding="utf-8")
        (p / "policy.json").write_text(json.dumps({"allow_restock": True, "max_total_goods_units": 9}), encoding="utf-8")
        (p / "logs" / "react.jsonl").write_text(json.dumps({"ts": 100, "action": "shop_inventory", "thought": "check"}) + "\n", encoding="utf-8")
        bdi = harness_bdi.extract_bdi(p)
        assert bdi["belief"]["total_units"] == 3
        assert len(bdi["belief"]["urgent_12h"]) == 1
        assert bdi["belief"]["goods_units"] == 2
        txt = harness_bdi.format_bdi_context(bdi)
        assert "[BDI Belief]" in txt and "[BDI Desire]" in txt and "[BDI Intention]" in txt
        path = p / "app/market-control/shop_catalog.json"
        old = json.loads(path.read_text("utf-8"))
        old["generated_at"] -= 100
        path.write_text(json.dumps(old), encoding="utf-8")
        belief = harness_bdi.extract_bdi(p)["belief"]
        assert not belief["stock_current"] and not belief["urgent_12h"]


def test_router_transitions_and_top5():
    with tempfile.TemporaryDirectory() as td:
        rp = Path(td) / "react.jsonl"
        rows = [
            {"action": "shop_inventory", "observation": '{"ok": true}'},
            {"action": "sales_handler", "observation": '{"ok": true}'},
            {"action": "shop_inventory", "observation": '{"ok": true}'},
            {"action": "sales_handler", "observation": '{"ok": true}'},
        ]
        rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        an = harness_tool_router.analyze_transitions(rp)
        assert any(t["flow"] == "shop_inventory -> sales_handler" and t["success_rate"] == 100.0 for t in an["transitions"])
        tools = ["sales_handler", "shop_inventory", "find_refund_candidate", "refund_verified", "supply_batch", "catalog_search", "market_snapshot"]
        top5 = harness_tool_router.select_top_k("결제한 상품 환불하고 싶어요", tools, an, k=5)
        assert len(top5) == 5
        top_names = [x["tool"] for x in top5]
        assert "find_refund_candidate" in top_names and "refund_verified" in top_names


def test_linter_flags_excessive_regex():
    clean_src = "def run(args, kit):\n    return {'ok': True}\n"
    r_clean = harness_tool_linter.lint_tool_source("clean_tool", clean_src)
    assert r_clean["status"] == "healthy" and not r_clean["feedback"]
    bad_src = "import re\ndef run(args, kit):\n" + "".join(f"    re.search(r'p{i}', '')\n" for i in range(35))
    r_bad = harness_tool_linter.lint_tool_source("regex_monster", bad_src)
    assert r_bad["status"] == "needs_refactor" and r_bad["regex_calls"] == 35
    assert any("정규식" in msg for msg in r_bad["feedback"])


def test_supply_outcomes():
    failure = {"observation":json.dumps({"ok":True,"result":{"ok":False,"blocked":"batch_verification_failed"}})}
    success = {"outcome":{"ok":True,"result":{"ok":True,"confirmed_total_credits":100}},
               "observation":'{"ok": true, "res'}
    partial = {"observation":'{"ok": true, "res'}
    stale = harness_tool_linter.result_counts([failure]*15, "supply_batch")
    assert stale["success_rate"] == 0 and stale["transport_ok"] == 15
    batch = harness_tool_linter.result_counts([failure, success, partial], "supply_batch")
    expected = dict(calls=3, ok=1, unknown=1, transport_ok=2, bought=1, success_rate=50,
                    fail=1, business_error=1, measured=2)
    assert {k:batch[k] for k in expected} == expected


def test_shared_outcomes():
    from test_harness_outcomes import batch
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        tools = root/"tools"/"supply_batch"
        tools.mkdir(parents=True)
        (tools/"logic.py").write_text("def run(): pass\n")
        log = root/"logs"/"react.jsonl"
        log.parent.mkdir()
        rows = []
        cases = [batch(ok=False,blocked="closed"),batch(ok=False,blocked="rate_limited"),
                 batch(rows=[dict(status="blocked",reason="cost_cap_unverified")]),
                 batch(ok=False,blocked="await_fresh_evidence")]
        base = harness_tool_router.select_top_k("", ["supply_batch"], {}, "sales_handler")
        for step in range(3):
            if step == 1:
                cases.append(batch(confirmed_total_credits=10417))
            if step == 2:
                cases.extend([batch(error="verification error"),batch(ok=False,blocked="batch_verification_failed")])
            rows = []
            for event in cases:
                rows.extend([{"action":"sales_handler","observation":'{"ok":true}'},event,{"action":"sleep"}])
            log.write_text("".join(json.dumps(dict(e,ts=time.time()+2))+"\n" for e in rows),encoding="utf-8")
            stats = harness_tool_router.analyze_transitions(log)
            entry = stats["tool_stats"]["supply_batch"]
            transition, = stats["transitions"]
            lint, = harness_tool_linter.lint_all_tools(root)["reports"]
            assert transition["count"] == len(cases) and transition["flow"] == "sales_handler -> supply_batch"
            assert {k:transition[k] for k in entry} == entry == lint["metrics"]
            assert entry["success_rate"] == [None,100.0,33.3][step]
            assert entry["policy_blocked"] == 3 and entry["rate_limited"] == 1
            assert lint["status"] == ("needs_refactor" if step == 2 else "healthy")
            if step < 2:
                assert harness_tool_router.select_top_k("", ["supply_batch"], stats, "sales_handler") == base


if __name__ == "__main__":
    test_bdi_extract_and_format()
    test_router_transitions_and_top5()
    test_linter_flags_excessive_regex()
    test_supply_outcomes()
    test_shared_outcomes()
    print("HARNESS_3PACK_TESTS_OK")
