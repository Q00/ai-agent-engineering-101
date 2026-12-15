"""Canonical Week 13 contract and event primitives for the public mock."""
import hashlib
import hmac
import json
from fractions import Fraction

ACCOUNTS = ("user", "seller", "platform")
CONTRACT_SCHEMA = "meshkit.transaction-contract/v1"
EVENT_SCHEMA = "meshkit.transaction-event/v1"
# Public classroom fixtures. They confer no authority outside this demo.
DEMO_KEYS = {
    "user": b"week13-public-demo-user",
    "seller": b"week13-public-demo-seller",
    "platform": b"meshkit-demo-key",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def tag(role, value):
    return hmac.new(DEMO_KEYS[role], canonical(value), hashlib.sha256).hexdigest()


def seal(body):
    return {"body": body, "hash": digest(body),
            "auth_tags": {role: tag(role, body) for role in ("user", "seller")}}


def verify_contract(wrapper):
    body = wrapper["body"]
    if (set(wrapper) != {"body", "hash", "auth_tags"}
            or body["schema"] != CONTRACT_SCHEMA
            or not hmac.compare_digest(wrapper["hash"], digest(body))):
        raise ValueError("invalid contract hash or schema")
    if (set(wrapper["auth_tags"]) != {"user", "seller"}
            or any(not hmac.compare_digest(wrapper["auth_tags"][role], tag(role, body))
                   for role in ("user", "seller"))):
        raise ValueError("invalid contract authentication")
    return body


def validate_mandate(mandate):
    if (set(mandate) != {"auto_limit", "trusted", "blocked"}
            or type(mandate["auto_limit"]) is not int or mandate["auto_limit"] < 0):
        raise ValueError("invalid mandate fields")
    for field in ("trusted", "blocked"):
        parties = mandate[field]
        if not isinstance(parties, list) or any(not isinstance(p, str) or not p for p in parties):
            raise ValueError(f"invalid mandate {field}")


def route_payment(wrapper, mandate):
    body = verify_contract(wrapper)
    validate_mandate(mandate)
    amount = body["offer"]["total"]
    if type(amount) is not int or amount <= 0:
        raise ValueError("invalid payment amount")
    seller = body["parties"]["seller"]
    if seller in mandate["blocked"]:
        return "reject"
    if seller in mandate["trusted"] and amount <= mandate["auto_limit"]:
        return "auto"
    return "confirm"


def settlement_deltas(amount):
    fee = round(Fraction(3 * amount, 100))
    return {"user": -amount, "seller": amount - fee, "platform": fee}


def event(wrapper, state, amount, fee, timestamp):
    timestamp_field = {"settled": "settled_at", "refunded": "refunded_at"}[state]
    payload = {"schema": EVENT_SCHEMA, "event": state, "contract_id": wrapper["body"]["contract_id"],
               "contract_hash": wrapper["hash"], "amount": amount, "fee": fee, timestamp_field: timestamp}
    return {**payload, "platform_auth_tag": tag("platform", payload)}
