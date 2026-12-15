"""SDK fixture regression for conditional information and the genuine recovery issuer."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
from unittest.mock import patch

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


EXACT = "G0026722f"
ALT = "G1234abcd"
ABSENT = "G03846d6f"
LEGACY_TEST = Path("codex-r4/conditional-checkout-5-test-frozen.py")
LEGACY_SHA = "4f04db840d76da75b722defef27dc113d094b233321375761fbdfa1598f47774"


def public_and_purchase_checks(run, kit, original, root):
    namespace = run.__globals__
    _, core = namespace["payment_core"]()
    fixture = original.Fixture(root, run=core.run, signer=kit)
    fixture.kit.testing = True
    fixture.kit.fixture_paths = fixture.db_path, root / "snapshots"
    fixture.kit.fixture_clock = lambda: fixture.now
    fixture.kit.fixture_market = core.Market
    fixture.open().close()
    exact = fixture.add_unit("fixture-exact", sku=EXACT, price=4500)
    alt = fixture.add_unit("fixture-alternative", sku=ALT, price=4400)
    listings = {
        EXACT: {"sku": EXACT, "name": "가상 키친타올 20개", "kind": "goods", "list_price": 4500},
        ALT: {"sku": ALT, "name": "가상 주방행주", "kind": "goods", "list_price": 4400},
    }
    for unit in (exact, alt):
        unit.update(kind="goods", supplied_at=fixture.now - 20)
    calls = []

    def get(url, *, params=None, headers=None, **kwargs):
        route = url.removeprefix(original.MOCK_MARKET)
        calls.append(route)
        if route == "/api/catalog":
            return fixture.response(url, deepcopy(list(listings.values())))
        return fixture.get(url, params=params, headers=headers, **kwargs)

    def prepare(targets=()):
        result = run({"op": "prepare", "target_skus": list(targets)}, fixture.kit)
        assert result["status"] == "prepared", result.get("reason")
        return result

    def select(prepared, sku):
        row = next(row for row in prepared["rows"] if row["sku"] == sku)
        return {key: row[key] for key in ("sku", "grade", "price_credits")}

    def held(prepared, text, span, targets=(), *, item=None, information=(), right=None, wait=None,
             quote=False, seconds=12, conditions=()):
        action = "conditional_quote" if quote else "hold"
        assent = "결제서 부탁" if quote else None
        return run({"op": "execute", "snapshot": prepared["snapshot"], "text": text,
                    "target_skus": list(targets), "budget_seconds": seconds,
                    "decision": {"action": action, "item": item, "conditions": list(conditions),
                                 "product_span": span, "assent_span": assent,
                                 "info_items": list(information)},
                    "broker": {key: value for key, value in (("right", right), ("wait", wait)) if value}}, fixture.kit)

    with patch.object(httpx, "get", get), patch.object(httpx, "post", fixture.post):
        prepared = prepare([EXACT])
        assert prepared["inventory_evidence"]["status"] == "available"
        result = held(prepared, f"{EXACT} 개별 포장이면 결제서 부탁", "개별 포장", [EXACT])
        fact, = result["verified_facts"]
        assert fact["reference_only"] and fact["name"] == "가상 키친타올 20개"
        assert fact["listing_count"] == 20 and fact["public_offer_price_credits"] == 4500
        assert result["reason"] == "model_hold" and result["payment_request"] == {"status": "not_issued"}
        assert "inventory_evidence" not in result
        assert "/api/ledger" not in calls
        limited = held(prepared, f"{EXACT} 결제서 부탁", EXACT, [EXACT],
                       item=select(prepared, EXACT), quote=True, seconds=3)
        assert limited["reason"] == "model_hold" and limited["verified_facts"][0]["sku"] == EXACT
        assert limited["payment_request"] == {"status": "not_issued"} and "/api/ledger" not in calls
        stock = {"source_span": "재고 있음", "kind": "current_stock", "operator": "eq", "value": True}
        read_only = held(prepared, "주방용품 재고 있음이 확인되면 결제서 부탁", "주방용품",
                         item=select(prepared, EXACT), quote=True, conditions=[stock])
        assert read_only["reason"] == "item_ambiguous"
        assert read_only["condition_report"] == [{"index": 0, "kind": "current_stock", "status": "unknown"}]
        assert read_only["verified_facts"][0]["sku"] == EXACT
        assert "확인된 재고 정보" in read_only["reply"] and "현재 판매 가능" in read_only["reply"]
        assert "현재 재고 확인 불가" not in read_only["reply"]
        assert "요청 상품을 하나로 확인하지 못했습니다" not in read_only["reply"]
        assert f"구매를 원하시면 {EXACT}를 지정해 주세요" in read_only["reply"]
        assert read_only["payment_request"] == {"status": "not_issued"} and "/api/ledger" not in calls

        assertions = ("없으면 없다고만 말해 주세요", "대체 상품은 필요 없어요")
        missing = prepare([ABSENT])
        assert missing["inventory_evidence"]["status"] == "not_owned"
        alternative = select(missing, ALT)
        for suffix in assertions:
            result = held(missing, f"{ABSENT} {suffix}", ABSENT, [ABSENT], information=[alternative])
            assert result["inventory_evidence"]["status"] == "not_owned"
            assert not result["verified_facts"] and ALT not in result["reply"]
        result = held(missing, f"{ABSENT} 없으면 대체 상품 추천해 주세요", ABSENT, [ABSENT],
                      information=[alternative])
        assert result["inventory_evidence"]["status"] == "not_owned"
        assert result["verified_facts"][0]["sku"] == ALT and ALT in result["reply"]
        assert "보유 재고에 없습니다" in result["reply"] and "현재 재고 확인 불가" not in result["reply"]
        for phrase in ("말고 다른 상품 알려주세요", "는 찾지 않음. 다른 상품 알려주세요"):
            result = held(missing, f"{ABSENT}{phrase}", ABSENT, [ABSENT], information=[alternative])
            assert "inventory_evidence" not in result and ABSENT not in result["reply"]
        result = held(missing, "가상 전동공구 재고가 있으면 결제서를 발급해 주세요", "전동공구")
        assert result["inventory_evidence"]["status"] == "no_candidate"
        assert result["inventory_evidence"]["sku"] is None and "보유 재고에 없습니다" not in result["reply"]

        # A newer observed grade/price is safe as public reference; the prepared
        # identity still cannot authorize signing at an altered quote.
        original_exact = select(prepared, EXACT)
        exact["grade"], exact["list_price"] = "B", 4700
        listings[EXACT]["list_price"] = 4700
        changed = held(prepared, f"{EXACT} 개별 포장인가요", EXACT, [EXACT], item=original_exact)
        fact, = changed["verified_facts"]
        assert fact["grade"] == "B" and fact["public_offer_price_credits"] == 4230
        assert changed["payment_request"] == {"status": "not_issued"}
        assert "checkout_jwt" not in changed["data"]
        exact["grade"], exact["list_price"] = "A", 4500
        listings[EXACT]["list_price"] = 4500

        fixture.add_unit("previous-purchase", sku="prior")
        previous_purchase = fixture.call({"text": "구매 prior"})
        owner_code = fixture.right(previous_purchase)
        fixture.settle(previous_purchase)
        assert fixture.sync()["current"]
        first_exact = fixture.call({"text": f"구매 {EXACT}"})
        assert first_exact["data"]["checkout_jwt"]
        queued = fixture.call({"text": f"구매 {EXACT} 권리 {owner_code}"})
        wait_code = fixture.right(queued, "대기")
        fixture.expire(exact)
        assert fixture.sync()["current"]
        replacement = fixture.add_unit("replacement-exact", sku=EXACT, price=4500)
        replacement.update(kind="goods", supplied_at=fixture.now - 20)

        public_core = core.issue_recovery.__globals__
        key = Ed25519PrivateKey.generate()
        policy = root / "recovery-policy.json"
        policy.write_bytes(namespace["canonical"]({
            "schema": "r4-service-recovery-policy-v1", "enabled": True,
            "verify_key": key.public_key().public_bytes(serialization.Encoding.Raw,
                                                        serialization.PublicFormat.Raw).hex(),
        }))
        policy.chmod(0o600)
        req = {"action": "service_recovery_grant", "op": "grant", "request_ref": sha256(b"fixture").hexdigest(),
               "snapshot_sha256": sha256(b"snapshot").hexdigest(), "snapshot_observed_at": fixture.now - 1,
               "snapshot_valid_until": fixture.now + 60, "at": fixture.now, "selection_zero": True,
               "coverage_complete": True, "product_inquiry": True, "right": owner_code}
        req["signature"] = key.sign(namespace["canonical"](req)).hex()
        with patch.dict(public_core, {"RECOVERY_POLICY": policy}), fixture.patches():
            grant = core.run({"_broker": req}, fixture.kit)
        assert grant["outcome"] == "service_recovery_granted" and "right_code" not in grant["data"]
        fixture.sync()
        prepared = prepare([EXACT])
        quote = select(prepared, EXACT)
        purchase = dict(item=quote, right=owner_code, wait=wait_code, quote=True)
        with patch.object(fixture.kit, "sign_jwt", return_value="invalid.fixture.jwt"):
            rejected = held(prepared, f"{EXACT} 결제서 부탁", EXACT, [EXACT], **purchase)
        assert rejected["payment_request"] == {"status": "not_issued"}
        with closing(fixture.open()) as db:
            assert db.execute("SELECT count(*) FROM recovery_use").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM sale").fetchone()[0] == 2
        issued = held(prepared, f"{EXACT} 결제서 부탁", EXACT, [EXACT], **purchase)
        assert issued["status"] == "issued", issued.get("reason")
        data = issued["data"]
        assert data["price"] == 4365 and data["recovery_discount_credits"] == data["wait_discount_credits"] == 45
        assert original.Fixture.payload(data["checkout_jwt"])["price"] == 4365
        replay = held(prepared, f"{EXACT} 결제서 부탁", EXACT, [EXACT], **purchase)
        assert replay["data"]["checkout_jwt"] == data["checkout_jwt"]
        reserved = prepare([EXACT])
        assert reserved["inventory_evidence"]["status"] == "owned_unavailable"
        unavailable = held(reserved, f"{EXACT} 재고가 있나요?", EXACT, [EXACT])
        assert unavailable["inventory_evidence"]["status"] == "owned_unavailable"
        assert "보유 재고에 없습니다" not in unavailable["reply"]
        with closing(fixture.open()) as db:
            assert db.execute("SELECT count(*) FROM recovery_use").fetchone()[0] == 1
            assert db.execute("SELECT count(*) FROM sale").fetchone()[0] == 3
        assert fixture.sends == 0


def test(run, kit):
    assert kit.testing
    wrapper = run.__globals__
    archived = {}
    raw = wrapper["pinned_bytes"](LEGACY_TEST, LEGACY_SHA)
    exec(compile(raw, str(LEGACY_TEST), "exec"), archived)
    previous = archived["test"](run, kit)
    _, _, original = wrapper["pinned_imports"](include_fixture=True)
    with tempfile.TemporaryDirectory(dir=wrapper["ROOT"]) as directory:
        relative = Path(directory).resolve().relative_to(Path.cwd().resolve())
        public_and_purchase_checks(run, kit, original, relative)
    return dict(previous, independent_hold_references=True, exact_absence_not_reservation=True,
                grounded_positive_target=True, exclusions_respected=True, fresh_grade_price=True,
                real_sdk_coupon_checkout_issuer=True, coupon_wait_and_mileage_stack=True, short_budget_read_only=True,
                invalid_signature_rolls_back_discount=True, duplicate_coupon_use_prevented=True,
                confirmed_stock_no_contradictory_hold_text=True, single_candidate_reports_next_sku=True)
