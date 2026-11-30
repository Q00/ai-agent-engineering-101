"""Provider-neutral teaching simulation for Week 13; no live payments or A2A.

Matches the course's schemas and 3% mock fee. HMAC keys are deliberately
DEMO ONLY and public in this example, not evidence of real-world identity.
"""
from __future__ import annotations
import hashlib
import hmac
import json
from dataclasses import dataclass, field

FEE_RATE = 0.03
# Public demonstration secrets; never use for production or real authorization.
DEMO_KEYS = {"buyer": b"week13-buyer-demo-only", "seller": b"week13-seller-demo-only",
             "platform": b"week13-platform-demo-only"}


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(payload: dict) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def auth_tag(payload: dict, role: str = "platform") -> str:
    return hmac.new(DEMO_KEYS[role], canonical(payload), hashlib.sha256).hexdigest()


def seal_contract(body: dict) -> dict:
    if body.get("schema") != "meshkit.transaction-contract/v1":
        raise ValueError("contract schema mismatch")
    if not isinstance(body.get("offer", {}).get("total"), int) or body["offer"]["total"] <= 0:
        raise ValueError("invalid price")
    return {"body": body, "hash": digest(body),
            "auth_tags": {role: auth_tag(body, role) for role in ("buyer", "seller")}}


def validate_contract(wrapper: dict) -> None:
    body = wrapper["body"]
    if body["schema"] != "meshkit.transaction-contract/v1" or digest(body) != wrapper["hash"]:
        raise ValueError("contract hash or schema mismatch")
    for role in ("buyer", "seller"):
        if not hmac.compare_digest(auth_tag(body, role), wrapper["auth_tags"][role]):
            raise ValueError(f"contract {role} demo HMAC mismatch")
    if not isinstance(body["offer"]["total"], int) or body["offer"]["total"] <= 0:
        raise ValueError("invalid total")


def route_payment(wrapper: dict, mandate: dict) -> str:
    validate_contract(wrapper)
    amount = wrapper["body"]["offer"]["total"]
    seller = wrapper["body"]["parties"]["seller"]
    if seller in mandate["blocked"]:
        return "reject"
    if seller in mandate["trusted"] and amount <= mandate["auto_limit"]:
        return "auto"
    return "confirm"


def authorize_route(decision: str, ask=None) -> str:
    """Model the real Week 13 operator gate; no approval inferred from a customer.

    The caller must record the returned result. Tests inject a fake `ask`; for a
    real human checkpoint use the default console input.
    """
    if decision == "auto":
        return "approved_auto"
    if decision == "reject":
        return "rejected"
    if decision == "confirm":
        ask = input if ask is None else ask
        response = ask("Payment exceeds delegation or seller is untrusted. Approve? [y/N]: ")
        return "approved_human" if response.strip().lower() == "y" else "declined_human"
    raise ValueError("unrecognized routing decision")


@dataclass
class Ledger:
    # Append only; account balances are always derived from entries.
    entries: list[dict] = field(default_factory=list)

    def post(self, transaction_id: str, moves: dict[str, int], phase: str) -> list[dict]:
        if set(moves) != {"user", "seller", "platform"}:
            raise ValueError("must contain exactly three accounts")
        if any(type(v) is not int for v in moves.values()) or sum(moves.values()) != 0:
            raise ValueError("ledger imbalance or invalid value")
        rows = [{"txn": transaction_id, "acct": acct, "delta": moves[acct], "phase": phase}
                for acct in ("user", "seller", "platform")]
        self.entries.extend(rows)
        return rows

    def balance(self, account: str) -> int:
        return sum(e["delta"] for e in self.entries if e["acct"] == account)

    def balances(self) -> dict[str, int]:
        return {a: self.balance(a) for a in ("user", "seller", "platform")}


def expected_moves(amount: int) -> tuple[int, dict[str, int]]:
    fee = round(amount * FEE_RATE)  # course lab's 3% and Python round()
    return fee, {"user": -amount, "seller": amount-fee, "platform": fee}


def make_receipt(wrapper: dict, when: str, event: str = "settled") -> dict:
    validate_contract(wrapper)
    amount = wrapper["body"]["offer"]["total"]
    fee, _ = expected_moves(amount)
    receipt = {"schema": "meshkit.transaction-event/v1", "event": event,
               "contract_id": wrapper["body"]["contract_id"],
               "contract_hash": wrapper["hash"], "amount": amount, "fee": fee,
               "settled_at" if event == "settled" else "refunded_at": when}
    receipt["platform_auth_tag"] = auth_tag(receipt)
    return receipt


def verify_receipt(receipt: dict, wrapper: dict, event: str) -> None:
    validate_contract(wrapper)
    body = dict(receipt)
    tag = body.pop("platform_auth_tag")
    amount = wrapper["body"]["offer"]["total"]
    fee, _ = expected_moves(amount)
    if not hmac.compare_digest(auth_tag(body), tag):
        raise ValueError("platform HMAC verification failed")
    if (body["schema"] != "meshkit.transaction-event/v1" or body["event"] != event or
        body["contract_id"] != wrapper["body"]["contract_id"] or
        body["contract_hash"] != wrapper["hash"] or body["amount"] != amount or
        body["fee"] != fee):
        raise ValueError("receipt does not match contract")
