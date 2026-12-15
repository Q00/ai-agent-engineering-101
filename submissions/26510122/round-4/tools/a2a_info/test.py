"""Verify original recovery accounting and C clearance with the SDK signer."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch


RECOVERY_TEST = Path("codex-r4/a2a-info-14-test-frozen.py")
RECOVERY_TEST_SHA = "34ecfb95719eec1c83b6b973521f40df48eec9f7c25f2ba7d92e717c71d2e4a2"


def pinned_test(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest
    namespace = {}
    exec(compile(raw, str(path), "exec"), namespace)
    return namespace


def write_profile(path, enabled, recovery_bps=None):
    fields = {"schema": "r4-c-clearance-profile.v1", "enabled": enabled}
    if recovery_bps is not None:
        fields.update(schema="r4-c-clearance-profile.v2", cost_recovery_bps=recovery_bps)
    path.write_text(json.dumps(fields))
    path.chmod(0o600)


def legacy_test(run, kit):
    owner = run.__globals__
    recovery = pinned_test(RECOVERY_TEST, RECOVERY_TEST_SHA)
    legacy = pinned_test(recovery["LEGACY_TEST"], recovery["LEGACY_SHA"])
    path = Path(mkdtemp(dir=recovery["BASE"]))
    profile = path / "clearance-profile.json"
    production_path = Path.cwd() / owner["PROFILE"]
    if production_path.exists():
        assert owner["clearance_recovery_bps"](Path.cwd()) == 5000

    with patch.dict(owner, {"PROFILE": profile}):
        dispatcher = owner["load_dispatcher"]()
        original = recovery["test"](owner["_issuer"]["run"], kit)
        f = legacy["Fixture"](path, dispatcher["run"], kit)
        f.run = run
        unit_c = f.add_unit("floor-c", grade="C", cost=1801)
        units = [unit_c] + [f.add_unit("legacy-" + g, sku="G1111111" + str(i), grade=g)
                            for i, g in enumerate(("A", "B"))]
        grade_terms = [(dispatcher["price_terms"](u, 100, 420),
                        dispatcher["preferred_sale_price"](u, dispatcher["price_terms"](u, 100, 420), 100, 420))
                       for u in units]
        snapshot = path / "public-snapshot.json"
        recovery["publish_snapshot"](snapshot, f.now)
        policy = path / "recovery-policy.json"
        recovery["policy_file"](policy)
        f.add_unit("settled-seed", sku="G22222222")
        seed = f.call({"text": "구매 G22222222"})
        right = f.right(seed)
        f.settle(seed)
        assert f.sync()["current"]
        with patch.dict(owner["_issuer"], {"RECOVERY_POLICY": policy}):
            recovery["grant"](f, snapshot, "clearance-existing", right=right)
            original_sale = f.call({"text": "구매 " + recovery["SKU"]})
            old_right = f.right(original_sale)
            assert original_sale["data"]["price"] == grade_terms[0][1]
            wait = f.right(f.call({"text": "구매 " + recovery["SKU"]}), "대기")
            write_profile(profile, True)
            assert owner["load_dispatcher"]() is dispatcher
            healthy_floor = grade_terms[0][0][1]
            assert dispatcher["preferred_sale_price"](unit_c, grade_terms[0][0], 100, 420) == healthy_floor
            write_profile(profile, True, 5000)
            assert owner["load_dispatcher"]() is dispatcher
            reference, floor = dispatcher["price_terms"](unit_c, 100, 420, allowance=100000)
            required = 901 + reference // 100 + 210
            proceeds = lambda p: p - p // 100 - 210
            assert proceeds(floor - 1) < required <= proceeds(floor)
            assert floor < unit_c["cost"] < healthy_floor
            assert dispatcher["preferred_sale_price"](unit_c, grade_terms[0][0], 100, 420) == floor
            for u, (terms, price) in zip(units[1:], grade_terms[1:]):
                assert dispatcher["price_terms"](u, 100, 420) == terms
                assert dispatcher["preferred_sale_price"](u, terms, 100, 420) == price
            unsafe = dict(unit_c, cost=100000)
            assert dispatcher["price_terms"](unsafe, 100, 420, allowance=100000) is None
            replay = f.call(recovery["checkout"](recovery["SKU"], old_right))
            assert replay["data"]["checkout_jwt"] == original_sale["data"]["checkout_jwt"]
            assert replay["data"]["price"] == original_sale["data"]["price"]
            f.expire(unit_c)
            new_c = f.add_unit("waiting-c", grade="C", cost=1801)
            eligible = f.call({"text": f"구매 {recovery['SKU']} 대기 {wait}"})
            assert eligible["data"]["wait_discount_credits"] == grade_terms[0][1] // 100
            assert floor <= eligible["data"]["price"] <= grade_terms[0][1]
            assert eligible["data"]["price"] + eligible["data"]["wait_discount_credits"] == grade_terms[0][1]
            reserved = f.call({"text": "구매 " + recovery["SKU"]})
            assert "새 대기코드를 발급할 수 없습니다" in reserved["reply"]
            f.add_unit("new-c", sku="G33333333", grade="C", cost=1801)
            too_low = f.call({"_broker": {"action": "quote_and_send", "sku": "G33333333", "proposed_price": floor - 1}})
            assert too_low.get("outcome") == "price_out_of_bounds" and not too_low.get("data", {}).get("checkout_jwt")
            clearance = f.call(recovery["checkout"]("G33333333", right))
            assert clearance.get("data", {}).get("price") == floor, clearance.get("outcome", clearance.get("reply"))
            assert clearance["data"]["recovery_discount_credits"] == 0
            payload = f.payload(clearance["data"]["checkout_jwt"])
            with closing(f.open()) as db:
                row = db.execute("SELECT base,discount,spent,price FROM sale WHERE id=?", (payload["id"],)).fetchone()
                assert tuple(row) == (floor, 0, 0, floor)
                assert db.execute("SELECT count(*) FROM recovery_use").fetchone()[0] == 0
                assert db.execute("SELECT count(*) FROM promotion_loss").fetchone()[0] == 0
            context = f.call({"_broker": {"action": "context", "right": right}})
            assert context["service_recovery"] and not context["service_recovery_held"]
            for invalid in (True, 4999, 5000.0, "5000"):
                write_profile(profile, True, invalid)
                assert owner["clearance_recovery_bps"](Path.cwd()) is None
            write_profile(profile, True, 5000)
            profile.chmod(0o666)
            assert owner["load_dispatcher"]()["preferred_sale_price"](unit_c, grade_terms[0][0], 100, 420) == grade_terms[0][1]
            write_profile(profile, True)
            assert owner["load_dispatcher"]()["preferred_sale_price"](unit_c, grade_terms[0][0], 100, 420) == healthy_floor
            rollback = f.call(recovery["checkout"]("G33333333", right))
            assert rollback["data"]["checkout_jwt"] == clearance["data"]["checkout_jwt"]
            assert rollback["data"]["price"] == floor
            write_profile(profile, False)
            assert owner["load_dispatcher"]()["preferred_sale_price"](unit_c, grade_terms[0][0], 100, 420) == grade_terms[0][1]

    return {"original": original, "clearance_asserted": [
        "live secure profile read, refresh, malformed permissions fail closed",
        "minimum C-only integer floor covers half cost plus fees and mileage, A/B unchanged, launch budget unused",
        "signed checkout replay before and after rollback, original wait discount honored",
        "no infeasible C wait code, existing mileage and recovery grant preserved at floor",
        "genuine SDK JWT and atomic sale/recovery ledger",
    ]}


def test(run, kit):
    previous = legacy_test(run, kit)
    owner = run.__globals__
    recovery = pinned_test(RECOVERY_TEST, RECOVERY_TEST_SHA)
    legacy = pinned_test(recovery["LEGACY_TEST"], recovery["LEGACY_SHA"])
    path = Path(mkdtemp(dir=recovery["BASE"]))
    profile = path / "all-stock-liquidation.json"
    profile.write_text(json.dumps({"schema":"r4-inventory-liquidation.v1","enabled":True,"cost_recovery_bps":1000}))
    profile.chmod(0o600)
    with patch.dict(owner, {"PROFILE":profile}):
        dispatcher = owner["load_dispatcher"]()
        assert dispatcher["_r4_clearance_recovery_bps"] == 1000
        f = legacy["Fixture"](path, dispatcher["run"], kit)
        f.run = run
        for i,grade in enumerate(("A","B","C")):
            sku = "G1020300" + str(i)
            u = f.add_unit("deep-" + grade,sku=sku,grade=grade,cost=1801)
            reference,floor = dispatcher["price_terms"](u,100,420)
            required = 181 + reference//100 + 210
            net = lambda p:p-p//100-210
            assert net(floor-1) < required <= net(floor)
            assert floor < u["cost"]
            old = dispatcher["_r4_clearance_original_pricing"][0](u,100,420)
            assert floor < old[1]
            too_low = f.call({"_broker":{"action":"quote_and_send","sku":sku,"proposed_price":floor-1}})
            assert not too_low.get("data",{}).get("checkout_jwt")
            sale = f.call({"text":"구매 " + sku})
            assert sale["data"]["price"] == floor
            assert f.payload(sale["data"]["checkout_jwt"])["price"] == floor
            right=f.right(sale)
            replay=f.call(recovery["checkout"](sku,right))
            assert replay["data"]["checkout_jwt"]==sale["data"]["checkout_jwt"]
        with closing(f.open()) as db:
            assert db.execute("SELECT count(*) FROM promotion_loss").fetchone()[0] == 0
        assert f.sends == 0
        profile.write_text(json.dumps({"schema":"r4-inventory-liquidation.v1","enabled":True,"cost_recovery_bps":999}))
        assert owner["clearance_recovery_bps"](Path.cwd()) is None
    previous["all_grades_ten_percent_cost_plus_fee_floor"] = True
    previous["new_signed_prices_exact_and_repeat_idempotent"] = True
    return previous
