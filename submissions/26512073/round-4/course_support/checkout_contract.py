"""Independent mocked acceptance cases; this file contains no checkout implementation."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import maroo
import market_kit as mk


def check(run):
    """Run only in forge_runner's isolated contract mode, with network disabled."""
    wallet = maroo.Wallet.generate()
    now = 2_000_000_000
    units = [dict(unit=f"contract-u{i}", id=f"contract-u{i}", sku="contract-milk",
                  shop="contract-shop", owner="contract-shop", kind="food", grade="A",
                  cost=1000, purchase_cost=1000, expires_at=now + 30 * 86400, cert=None)
             for i in (1, 2)]
    kit = SimpleNamespace(testing=True, name="contract-shop", market="https://contract.invalid",
                          shop_url="https://shop.contract.invalid", entities=["shop"],
                          addresses={"shop": wallet.address},
                          token=lambda role: "offline-contract-token",
                          address=lambda role: wallet.address, canon=mk.canon,
                          sign_jwt=lambda payload, role: mk.jwt_sign(wallet, payload))
    cases, failures = [], []

    def transport(client, request, *args, **kwargs):
        if request.url.host != "contract.invalid" or request.url.path != "/api/inventory":
            raise AssertionError("acceptance fixtures allow mocked inventory GET only; no live requests")
        assert request.method == "GET", "inventory must be read, not changed"
        assert request.headers.get("authorization") == "Bearer offline-contract-token", "inventory needs shop authentication"
        return httpx.Response(200, json={"units": units}, request=request)

    def invoke(**overrides):
        args = dict(unit="contract-u1", sku="contract-milk", price=1800,
                    extra_cost=0, min_hours=1, warranty_hours=0)
        args.update(overrides)
        return run(args, kit)

    def reject(**overrides):
        try:
            result = invoke(**overrides)
        except (ValueError, TypeError, AssertionError, RuntimeError):
            return
        assert isinstance(result, dict) and result.get("error") and not result.get("checkout_jwt"), "must reject issuance explicitly"

    def has_unit(value, unit):
        if isinstance(value, dict):
            return any(k == unit or has_unit(v, unit) for k, v in value.items())
        if isinstance(value, list):
            return any(has_unit(v, unit) for v in value)
        return value == unit

    def persisted(unit):
        for file in Path.cwd().rglob("*.json"):
            try:
                if has_unit(json.loads(file.read_text(encoding="utf-8")), unit):
                    return True
            except (ValueError, OSError):
                continue
        return False

    def case(label, fn):
        try:
            fn()
            cases.append(label)
        except Exception as error:
            failures.append(f"{label}: {type(error).__name__}: {error}")

    def valid_signature():
        result = invoke()
        assert isinstance(result, dict) and result.get("checkout_jwt"), "return checkout_jwt, not a fabricated reference"
        payload = mk.jwt_payload(result["checkout_jwt"], wallet.address)
        assert payload, "checkout signature must verify against the ephemeral shop wallet"
        for key, value in dict(shop=kit.name, shop_url=kit.shop_url, unit="contract-u1",
                               item="contract-milk", price=1800, currency="credits").items():
            assert payload.get(key) == value, f"signed {key} must match verified sale terms"
        assert payload.get("id") and payload.get("task") and payload.get("iat"), "missing clearing payload fields"

    def separate_holds():
        result = invoke(unit="contract-u2")
        assert isinstance(result, dict) and result.get("checkout_jwt"), "second distinct unit should be issuable"
        assert persisted("contract-u1"), "issuing another unit erased or omitted the first unit's hold"
        assert persisted("contract-u2"), "second hold was not persisted"

    def expired():
        original = units[0]["expires_at"]
        units[0]["expires_at"] = now - 1
        try:
            reject()
        finally:
            units[0]["expires_at"] = original

    # No real HTTP call, wallet key, transfer or business-state file is used.
    with patch.object(httpx.Client, "send", transport), patch("time.time", return_value=now):
        case("valid_signed_checkout", valid_signature)
        case("preserve_two_unit_holds", separate_holds)
        case("fresh_food_flag_is_not_loss_evidence", lambda: reject(price=900, near_expiry_verified=True))
        case("reject_expired_food", expired)
        case("respect_customer_shelf_life", lambda: reject(min_hours=31 * 24))
        case("reject_unknown_unit", lambda: reject(unit="missing-unit"))
        case("reject_mismatched_sku", lambda: reject(sku="different-sku"))
        case("reject_negative_extra_cost", lambda: reject(extra_cost=-1))
        case("reject_nonfinite_cost", lambda: reject(extra_cost=float("nan")))
    if failures:
        raise AssertionError("Independent checkout acceptance failed: " + json.dumps(failures))
    return {"passed_cases": cases, "scope": "mocked contract only; expiry-loss boundary and real settlement still require review"}
