"""Offline recovery accounting fixtures with the SDK's ephemeral signer."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


BASE = Path("state/r4-benefits/tests")
LEGACY_TEST = Path("codex-r4/a2a-info-13-test-frozen.py")
LEGACY_SHA = "5e267fce4e18da3b3f16d118a79200fc394b5b58e4960049671fd4d5b6973e51"
FIXTURE_SIGNER = Ed25519PrivateKey.from_private_bytes(b"\x42" * 32)
SKU = "G0026722f"


def json_bytes(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def signed_request(snapshot, now, ref, **changes):
    raw = snapshot.read_bytes()
    witness = json.loads(raw)
    request = {
        "action": "service_recovery_grant", "op": "grant",
        "request_ref": sha256(ref.encode()).hexdigest(),
        "snapshot_sha256": sha256(raw).hexdigest(),
        "snapshot_observed_at": witness["observed_at"],
        "snapshot_valid_until": witness["valid_until"],
        "selection_zero": True, "coverage_complete": True, "product_inquiry": True,
        "right": None, "at": now,
    }
    request.update(changes)
    request["signature"] = FIXTURE_SIGNER.sign(json_bytes(request)).hex()
    return {"_broker": request}


def publish_snapshot(path, now, *, offset=120):
    path.write_bytes(json_bytes({
        "schema": "outseop-r4.customer-offers.v1", "shop": "outseop-r4",
        "observed_at": now - 30, "valid_until": now + offset, "units": [],
    }))


def counts(f):
    with closing(f.open()) as db:
        return tuple(db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("account", "recovery_grant", "recovery_use", "sale"))


def checkout(sku, right, wait=None):
    suffix = " 대기 " + wait if wait else ""
    return {"text": f"구매 {sku} 권리 {right}{suffix}"}


def policy_file(path, *, enabled=True, mode=0o600):
    path.write_bytes(json_bytes({
        "schema": "r4-service-recovery-policy-v1", "enabled": enabled,
        "verify_key": FIXTURE_SIGNER.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex(),
    }))
    path.chmod(mode)


def authorization_tests(f, policy, snapshot):
    options = (
        {"selection_zero": False}, {"coverage_complete": False}, {"product_inquiry": False},
        {"right": "t" * 43}, {"right": ""}, {"at": f.now - 61}, {"at": f.now + 1},
        {"snapshot_sha256": "invalid-digest"}, {"snapshot_observed_at": f.now + 1},
        {"snapshot_observed_at": -1}, {"snapshot_valid_until": f.now - 1},
    )
    for i, change in enumerate(options):
        denial = f.call(signed_request(snapshot, f.now, f"invalid-{i}", **change))
        assert denial["outcome"] in ("service_recovery_unavailable", "unverified_right")
    tampered = signed_request(snapshot, f.now, "tamper")
    tampered["_broker"]["request_ref"] = "a" * 64
    assert f.call(tampered)["outcome"] == "service_recovery_unavailable"
    wrong_snapshot = signed_request(snapshot, f.now, "snapshot-tamper")
    wrong_snapshot["_broker"]["snapshot_sha256"] = "a" * 64
    assert f.call(wrong_snapshot)["outcome"] == "service_recovery_unavailable"
    publish_snapshot(snapshot, f.now, offset=0)
    assert f.call(signed_request(snapshot, f.now, "stale"))["outcome"] == "service_recovery_unavailable"
    publish_snapshot(snapshot, f.now)
    policy_file(policy, enabled=False)
    assert f.call(signed_request(snapshot, f.now, "disabled"))["outcome"] == "service_recovery_unavailable"
    policy_file(policy, mode=0o640)
    assert f.call(signed_request(snapshot, f.now, "unsafe"))["outcome"] == "service_recovery_unavailable"
    policy_file(policy)
    assert counts(f) == (0, 0, 0, 0)


def grant(f, snapshot, ref, *, right=None):
    publish_snapshot(snapshot, f.now)
    request = signed_request(snapshot, f.now, ref, right=right)
    result = f.call(request)
    assert result["outcome"] == "service_recovery_granted"
    assert result["data"]["service_recovery"] == {
        "rate_bps": 100, "max_credits": 1000, "expires_at": f.now + 7 * 86400, "uses": 1,
    }
    assert "right_code" in result["data"] if right is None else "right_code" not in result["data"]
    replay = f.call(request)
    assert replay["outcome"] == "service_recovery_already_dispatched" and "data" not in replay
    return result["data"].get("right_code", right)


def financial_tests(f, snapshot):
    seed_sku = "seed"
    f.add_unit("seed-unit", sku=seed_sku)
    seed = f.call({"text": "구매 " + seed_sku})
    right = f.right(seed)
    f.settle(seed)
    assert f.sync()["current"]
    assert grant(f, snapshot, "existing", right=right) == right
    duplicate = f.call(signed_request(snapshot, f.now, "different-ref", right=right))
    assert duplicate["outcome"] == "service_recovery_already_active"
    assert "right_code" not in duplicate["data"]
    context = f.call({"_broker": {"action": "context", "right": right}})
    assert context["service_recovery"] == duplicate["data"]["service_recovery"]
    assert context["service_recovery_held"] is False
    active_balance = f.call({"text": "잔액 권리 " + right})
    assert active_balance["data"]["service_recovery"] == context["service_recovery"]
    assert "KST" in active_balance["reply"] and right not in active_balance["reply"]

    first_unit = f.add_unit("pinned")
    first = f.call({"text": "구매 " + SKU})
    assert first["data"]["recovery_discount_credits"] == 0
    queued = f.call(checkout(SKU, right))
    wait = f.right(queued, "대기")
    f.expire(first_unit)
    f.add_unit("next")
    stacked = f.call(checkout(SKU, right, wait))
    assert stacked["data"]["wait_discount_credits"] == 45
    assert stacked["data"]["recovery_discount_credits"] == 45
    assert stacked["data"]["price"] == 4365
    jwt = stacked["data"]["checkout_jwt"]
    sale_id = f.payload(jwt)["id"]
    with closing(f.open()) as db:
        row = db.execute("SELECT base,discount,spent,price FROM sale WHERE id=?", (sale_id,)).fetchone()
        assert tuple(row) == (4500, 90, 45, 4365)
        assert db.execute("SELECT amount FROM recovery_use WHERE sale_id=?", (sale_id,)).fetchone()[0] == 45
    assert f.call(checkout(SKU, right))["data"] == stacked["data"]
    cancel = f.call({"text": f"취소 {SKU} 권리 {right}"})
    assert "시장" in cancel["reply"] and "중복 적용되지 않습니다" in cancel["reply"]
    context = f.call({"_broker": {"action": "context", "right": right}})
    assert context["service_recovery"] is None and context["service_recovery_held"] is True
    held_balance = f.call({"text": "잔액 권리 " + right})
    assert held_balance["data"]["service_recovery_held"] is True
    assert "이전 결제권에 서비스 회복 할인이 예약" in held_balance["reply"]
    f.expire(next(unit for unit in f.units if unit["unit"] == "next"))
    assert f.sync()["current"]
    f.add_unit("alternate", sku="alternate")
    alternate = f.call(checkout("alternate", right))
    assert alternate["data"]["recovery_discount_credits"] == 0
    assert "이전 결제권에 서비스 회복 할인이 예약" in alternate["reply"]
    with closing(f.open()) as db:
        assert db.execute("SELECT status FROM sale WHERE id=?", (sale_id,)).fetchone()[0] == "missing"
        assert db.execute("SELECT count(*) FROM recovery_use").fetchone()[0] == 1
    f.settle(stacked)
    assert f.sync()["current"]
    with closing(f.open()) as db:
        assert db.execute("SELECT status FROM sale WHERE id=?", (sale_id,)).fetchone()[0] == "settled"
        assert db.execute("SELECT count(*) FROM recovery_use").fetchone()[0] == 1
    repeat = f.call(signed_request(snapshot, f.now, "within-week", right=right))
    assert repeat["outcome"] == "service_recovery_unavailable"


def floor_and_concurrency_tests(f, policy, snapshot, run):
    right = grant(f, snapshot, "new-account")
    sku = "at-floor"
    unit = f.add_unit("floor-unit", sku=sku)
    minimum = f.src["price_terms"](unit, 100, 420)[1]
    near_floor = minimum + 1
    request = {"_broker": {"action": "quote_and_send", "sku": sku, "right": right,
                           "proposed_price": near_floor, "commit": "fixture-floor"}}
    floor_sale = f.call(request)
    assert floor_sale["data"]["price"] == near_floor
    assert floor_sale["data"]["recovery_discount_credits"] == 0
    assert "만료 시각까지 남아 있습니다" in floor_sale["reply"]
    assert f.call(checkout(sku, right)) == floor_sale
    assert counts(f) == (1, 1, 0, 1)

    f.add_unit("expensive-1", sku="first-high", price=250000)
    f.add_unit("expensive-2", sku="second-high", price=250000)
    with patch.object(f.kit, "sign_jwt", return_value="invalid"):
        assert "data" not in f.call(checkout("first-high", right))
    assert counts(f) == (1, 1, 0, 1)

    # Disabled issuance preserves an existing promise.
    policy_file(policy, enabled=False)
    with f.patches(), ThreadPoolExecutor(max_workers=2) as threads:
        replies = list(threads.map(lambda sku: run(checkout(sku, right), f.kit),
                                   ("first-high", "second-high")))
    assert sorted(reply["data"]["recovery_discount_credits"] for reply in replies) == [0, 1000]
    assert sorted(reply["data"]["price"] for reply in replies) == [249000, 250000]
    assert counts(f) == (1, 1, 1, 3)
    policy_file(policy)


def budget_and_expiry_tests(f, snapshot):
    f.fail_inventory = True
    f.fail_ledger = True
    rights = [grant(f, snapshot, f"bounded-{i}") for i in range(20)]
    blocked = f.call(signed_request(snapshot, f.now, "over-cap"))
    assert blocked["outcome"] == "service_recovery_unavailable"
    assert counts(f) == (20, 20, 0, 0)
    f.fail_inventory = False
    f.fail_ledger = False
    protected_rights = []
    for serial in range(21):
        sku = f"previous-purchase-{serial}"
        f.add_unit(f"previous-unit-{serial}", sku=sku)
        sale = f.call({"text": "구매 " + sku})
        protected_rights.append(f.right(sale))
        f.settle(sale)
        assert f.sync()["current"]
    for serial, right in enumerate(protected_rights[:20]):
        grant(f, snapshot, f"protected-{serial}", right=right)
    blocked = f.call(signed_request(snapshot, f.now, "over-verified-cap", right=protected_rights[20]))
    assert blocked["outcome"] == "service_recovery_unavailable"
    assert counts(f) == (41, 40, 0, 21)
    f.advance(7 * 86400 - 30)
    publish_snapshot(snapshot, f.now)
    cap_denial = signed_request(snapshot, f.now, "denied-before-cap-opens")
    assert f.call(cap_denial)["outcome"] == "service_recovery_unavailable"
    f.advance(30)
    replay = f.call(cap_denial)
    assert replay["outcome"] == "service_recovery_unavailable" and "data" not in replay
    f.add_unit("after-expiry")
    expired = f.call(checkout(SKU, rights[0]))
    assert expired["data"]["recovery_discount_credits"] == 0
    for serial in range(20):
        grant(f, snapshot, f"fresh-anonymous-{serial}")
    no_pool_switch = f.call(signed_request(snapshot, f.now, "unpaid-renewal", right=rights[0]))
    assert no_pool_switch["outcome"] == "service_recovery_unavailable"
    f.add_unit("unsettled-first", sku="unsettled-first")
    first = f.call({"text": "구매 unsettled-first"})
    unpaid_existing = f.call(signed_request(snapshot, f.now, "unpaid-existing", right=f.right(first)))
    assert unpaid_existing["outcome"] == "service_recovery_unavailable"
    f.settle(expired)
    assert f.sync()["current"]
    grant(f, snapshot, "renewed-after-verified-purchase", right=rights[0])
    assert counts(f) == (62, 61, 0, 23)


def test(run, kit):
    raw = LEGACY_TEST.read_bytes()
    assert sha256(raw).hexdigest() == LEGACY_SHA
    legacy = {}
    exec(compile(raw, str(LEGACY_TEST), "exec"), legacy)
    inner_run = run.__globals__["_dispatcher"]["run"]
    original_checks = legacy["test"](inner_run, kit)
    base = Path(mkdtemp(dir=BASE))
    policy = base / "policy.json"
    snapshot = base / "public-snapshot.json"

    def fixture():
        f = legacy["Fixture"](Path(mkdtemp(dir=base)), inner_run, kit)
        f.run = run
        return f

    with patch.dict(run.__globals__, {"RECOVERY_POLICY": policy}):
        policy_file(policy)
        f = fixture()
        publish_snapshot(snapshot, f.now)
        authorization_tests(f, policy, snapshot)
        financial_tests(fixture(), snapshot)
        floor_and_concurrency_tests(fixture(), policy, snapshot, run)
        budget_and_expiry_tests(fixture(), snapshot)
    return {
        "original_dispatcher": original_checks,
        "recovery_asserted": [
            "signed complete product inquiry; freshness; tamper; valid existing and new bearer",
            "one grant per request and owner window; separate 20-slot caps; seven-day expiry",
            "authenticated cap denial remains denied on signed replay after capacity reopens",
            "floor; waiting discount; mileage; signed checkout; concurrent single use",
            "sign failure rollback; disabled issuance honors existing grant; separate receipt fields",
            "verified account context and balance distinguish available from held recovery",
            "cancel and removal keep signed discount held; independently verified settlement",
        ],
    }
