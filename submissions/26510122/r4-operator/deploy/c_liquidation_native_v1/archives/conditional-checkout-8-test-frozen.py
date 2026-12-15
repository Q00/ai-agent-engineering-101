"""Official SDK fixtures for typed checkout mechanics and authorization."""
from base64 import b64encode
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from eth_account import Account
from eth_account.messages import encode_defunct

EXACT = "G0026722f"
FOOD = "F12345001"
ABSENT = "G03846d6f"


def exact(sku):
    return {"kind": "exact_sku", "sku": sku, "label": None}


def product(label):
    return {"kind": "product", "sku": None, "label": label}


def reference(row):
    return {name: row[name] for name in ("sku", "grade", "price_credits")}


def counts(fixture):
    with closing(fixture.open()) as db:
        return tuple(db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("sale", "recovery_use", "broker_commit"))


def test(run, kit):
    assert kit.testing
    implementation = run.__globals__
    base = implementation["load_mechanics"]()
    core = implementation["load_issuer"](base)
    _, _, original = base.pinned_imports(include_fixture=True)
    base.ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base.ROOT) as directory:
        fixture_path = Path(directory).resolve()
        exercise(run, kit, implementation, base, core, original, fixture_path)
    return {
        "typed_model_intent_without_client_text": True, "bound_host_authority": True,
        "bad_signature_and_tampered_target_fail_before_market_read": True, "authority_expiry": True,
        "known_stock_information_separate_from_checkout": True, "signed_food_expiry": True,
        "listing_title_interpretation_requires_host_literal_evidence": True,
        "listing_title_grade_and_size_provenance_preserved": True,
        "exact_missing_and_protected_alternatives": True, "generic_no_match_requires_explicit_model_selection": True,
        "incomplete_or_unsupported_condition_blocks_checkout": True, "exact_alt_never_signed": True,
        "live_a2a14_price_floor": True, "signed_payload_conditions_use_final_price": True,
        "recovery_wait_mileage_same_transaction": True, "bad_signature_rolls_back_use": True,
        "signed_dispatch_replay_no_duplicate": True, "live_calls": 0,
    }


def exercise(run, kit, implementation, base, core, original, root):
    f = original.Fixture(root, run=core.run, signer=kit)
    f.kit.testing = True
    f.kit.fixture_market = core.Market
    f.kit.fixture_paths = f.db_path, root / "snapshots"
    f.kit.fixture_clock = lambda: f.now
    f.open().close()
    standard_unit = f.add_unit("fixture-exact", sku=EXACT, price=4500)
    standard_unit.update(kind="goods", supplied_at=f.now - 30)
    food = f.add_unit("fixture-food", sku=FOOD, price=5500, grade="B")
    food.update(kind="food", supplied_at=int(f.now) - 60, expires_at=int(f.now) - 60 + 72 * 3600)
    catalogue = [
        {"sku": EXACT, "name": "가상 키친타올 20개", "kind": "goods", "list_price": 4500},
        {"sku": FOOD, "name": "가상 식품 200g", "kind": "food", "list_price": 5500, "shelf_hours": 72},
    ]
    bank = Account.create()
    cert = {"unit": food["unit"], "sku": FOOD, "shop": core.SHOP, "kind": "food",
            "supplied_at": food["supplied_at"], "expires_at": food["expires_at"], "grade": None}
    food["cert"] = {"cert": cert, "sig": b64encode(
        bank.sign_message(encode_defunct(primitive=implementation["canonical"](cert))).signature).decode()}
    chain = {"rpc": original.MOCK_RPC, "chain_id": 450815, "credit_wei": original.COIN,
             "market_address": bank.address, "market_fee_bps": 100, "network_fee_credits": 420}
    reads = []

    def market_get(url, *, params=None, headers=None, **kwargs):
        assert url.startswith(original.MOCK_MARKET + "/")
        route = url.removeprefix(original.MOCK_MARKET)
        reads.append(route)
        if route == "/api/catalog":
            return f.response(url, deepcopy(catalogue))
        if route == "/api/chain":
            return f.response(url, deepcopy(chain))
        return f.get(url, params=params, headers=headers, **kwargs)

    key = Ed25519PrivateKey.generate()
    policy = root / "verify-policy.json"
    policy.write_text(json.dumps({
        "schema": "r4-service-recovery-policy-v1", "enabled": True,
        "verify_key": key.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw).hex(),
    }))
    policy.chmod(0o600)
    public_core = core.issue_recovery.__globals__
    issuer_context = core.run.__globals__

    def prepare():
        response = run({"op": "prepare"}, f.kit)
        assert response["status"] == "prepared", response.get("reason")
        return response

    def request(prepared, *, target=None, item=None, info=(), action="hold", complete=True,
                conditions=(), allow=False, match="match", broker=None, name="request", budget=12, age=0,
                title_facts=None):
        args = {
            "op": "execute", "snapshot": prepared["snapshot"], "budget_seconds": budget,
            "decision": {"action": action, "item": item, "target": target or exact(EXACT),
                         "allow_alternatives": allow, "info_items": list(info), "conditions_complete": complete,
                         "conditions": list(conditions), "inventory_match": match},
            "broker": broker or {},
            "authority": {"request_ref": sha256(name.encode()).hexdigest(), "at": f.now - age,
                          "valid_until": min(f.now - age + 30, prepared["valid_until"])},
        }
        if title_facts is not None:
            args["decision"]["title_facts"] = title_facts
        args["authority"]["signature"] = key.sign(implementation["auth_payload"](args)).hex()
        return args

    with patch.dict(implementation, {"load_issuer": lambda module: core, "AUTH_POLICY": policy}), \
         patch.dict(public_core, {"RECOVERY_POLICY": policy}), patch.dict(issuer_context, {"DB": f.db_path}), \
         patch.object(httpx, "get", market_get), patch.object(httpx, "post", f.post):
        prepared = prepare()
        exact_ref = reference(next(row for row in prepared["rows"] if row["sku"] == EXACT))
        food_row = next(row for row in prepared["rows"] if row["sku"] == FOOD)
        assert food_row["food_expiry_verified"] is True
        food_ref = dict(reference(food_row), relation="alternative")

        bad = request(prepared, name="tampered", item=deepcopy(exact_ref), action="conditional_quote")
        bad["decision"]["item"]["price_credits"] -= 1
        reads.clear()
        assert run(bad, f.kit)["reason"] == "invalid_authority"
        assert not reads and counts(f) == (0, 0, 0)
        plaintext = request(prepared)
        plaintext["text"] = "Even legacy customer text is outside the approved wire contract"
        assert run(plaintext, f.kit)["reason"] == "invalid_request"
        assert not reads
        expired = request(prepared, age=40)
        assert run(expired, f.kit)["reason"] == "invalid_authority" and not reads
        non_numeric = request(prepared, conditions=[{"kind": "price_credits", "operator": "lte", "value": "4500"}])
        assert run(non_numeric, f.kit)["reason"] == "invalid_request" and not reads
        count_condition = {"kind": "listing_count", "operator": "eq", "value": 20}
        interpreted_title = {"sku": EXACT, "kind": "listing_count", "value": 20, "evidence": "20개"}
        too_little = request(prepared, item=exact_ref, conditions=[count_condition])
        result = run(too_little, f.kit)
        assert "listing_count" not in result["verified_facts"][0]
        assert result["condition_report"][0]["status"] == "unknown"
        typed = request(prepared, item=exact_ref, conditions=[count_condition], title_facts=[interpreted_title])
        interpreted = run(typed, f.kit)
        line, = interpreted["verified_facts"]
        assert line["listing_count"] == 20 and line["title_facts"][0]["provenance"] == "model_title_interpretation"
        assert interpreted["condition_report"][0]["status"] == "verified"
        catalogue[0]["name"] = "가상 키친타올 24개"
        changed_title = run(typed, f.kit)
        assert "listing_count" not in changed_title["verified_facts"][0]
        assert changed_title["condition_report"][0]["status"] == "unknown"
        catalogue[0]["name"] = "가상 키친타올 20개"

        original_request = request(prepared, target=exact(ABSENT), info=[food_ref])
        missing = run(original_request, f.kit)
        assert missing["inventory_evidence"]["status"] == "not_owned" and not missing["verified_facts"]
        offered = run(request(prepared, target=exact(ABSENT), info=[food_ref], allow=True), f.kit)
        fact, = offered["verified_facts"]
        assert offered["inventory_evidence"]["status"] == "not_owned" and fact["sku"] == FOOD
        assert fact["market_food_expiry"] is True and fact["remaining_seconds"] > 0
        assert "현재 재고 확인 불가" not in offered["reply"] and FOOD in offered["reply"]
        broad = request(prepared, target=product("분무기"), match="no_candidate")
        assert run(broad, f.kit)["inventory_evidence"]["status"] == "no_candidate"
        unsure = request(prepared, target=product("분무기"), match="unknown")
        assert "inventory_evidence" not in run(unsure, f.kit)

        f.add_unit("settled-prior", sku="prior")
        previous = f.call({"text": "구매 prior"})
        right = f.right(previous)
        f.settle(previous)
        with closing(f.open()) as db:
            assert core.reconcile(db, core.Market(f.kit), f.now)
        reserved = f.call({"text": "구매 " + EXACT})
        assert reserved["data"]["checkout_jwt"]
        queued = f.call({"text": f"구매 {EXACT} 권리 {right}"})
        wait = f.right(queued, "대기")
        f.expire(standard_unit)
        with closing(f.open()) as db:
            assert core.reconcile(db, core.Market(f.kit), f.now)
        new_unit = f.add_unit("replacement-exact", sku=EXACT, price=4500)
        new_unit.update(kind="goods", supplied_at=f.now - 30)
        grant = {"action": "service_recovery_grant", "op": "grant", "request_ref": sha256(b"benefit").hexdigest(),
                 "snapshot_sha256": sha256(b"fixture-snapshot").hexdigest(), "snapshot_observed_at": f.now - 1,
                 "snapshot_valid_until": f.now + 45, "selection_zero": True, "coverage_complete": True,
                 "product_inquiry": True, "right": right, "at": f.now}
        grant["signature"] = key.sign(implementation["canonical"](grant)).hex()
        with f.patches():
            obtained = core.run({"_broker": grant}, f.kit)
        assert obtained["outcome"] == "service_recovery_granted", obtained["outcome"]

        prepared = prepare()
        item = reference(next(row for row in prepared["rows"] if row["sku"] == EXACT))
        broker = {"right": right, "wait": wait}
        incomplete = request(prepared, item=item, action="conditional_quote", broker=broker, complete=False)
        stopped = run(incomplete, f.kit)
        assert stopped["reason"] == "unresolved_condition" and stopped["verified_facts"][0]["sku"] == EXACT
        unknown = request(prepared, item=item, action="conditional_quote", broker=broker,
                          conditions=[{"kind": "individual_wrap", "operator": "eq", "value": True}])
        assert run(unknown, f.kit)["status"] == "held"
        short = request(prepared, item=item, action="conditional_quote", broker=broker, budget=3)
        assert run(short, f.kit)["status"] == "held"
        wrong_sku = request(prepared, item=item, target=exact(ABSENT), allow=True, action="conditional_quote")
        assert run(wrong_sku, f.kit)["status"] == "held"
        bad_price = request(prepared, item=dict(item, price_credits=1), action="conditional_quote", broker=broker)
        assert run(bad_price, f.kit)["status"] == "held"
        final = request(prepared, item=item, action="conditional_quote", broker=broker, name="typed-real-issuer",
                        title_facts=[interpreted_title],
                        conditions=[{"kind": "price_credits", "operator": "eq", "value": 4365}, count_condition])
        baseline_counts = counts(f)
        with patch.object(f.kit, "sign_jwt", return_value="invalid.fixture.jwt"):
            assert run(final, f.kit)["reason"] == "invalid_checkout_signature"
        assert counts(f) == baseline_counts
        issued = run(final, f.kit)
        assert issued["status"] == "issued", issued.get("reason")
        data = issued["data"]
        assert data["price"] == 4365 == original.Fixture.payload(data["checkout_jwt"])["price"]
        assert data["wait_discount_credits"] == data["recovery_discount_credits"] == 45
        assert issued["condition_report"] == [{"index": 0, "kind": "price_credits", "status": "verified"},
                                              {"index": 1, "kind": "listing_count", "status": "verified"}]
        once = counts(f)
        run(final, f.kit)
        assert counts(f) == once and once[1] == 1 and f.sends == 0
