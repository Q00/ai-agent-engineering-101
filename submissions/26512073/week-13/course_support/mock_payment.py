# Source: Q00/ai-agent-engineering-101, week-13-en.html, supplied mock_payment.py.
# Course material CC BY-NC-SA 4.0. Educational mock only; the literal key below is a public demo key.
# MeshKit mock payment layer: a minimal implementation that bundles routing, settlement and receipts
import hashlib, hmac, json, time
from dataclasses import dataclass, field, asdict

PLATFORM_SECRET = b"meshkit-demo-key"   # For the demo. Never hardcode this in a real service
FEE_RATE = 0.03                       # Platform fee 3%

def canonical(payload: dict) -> bytes:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    return body

def digest(payload: dict) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()

def auth_tag(payload: dict) -> str:
    # Authentication and integrity tag for an event made by the platform. Not a non-repudiation digital signature.
    return hmac.new(PLATFORM_SECRET, canonical(payload), hashlib.sha256).hexdigest()

class Ledger:
    # append-only ledger: balances are not stored, they are computed as the sum of entries
    def __init__(self):
        self.entries = []                # a list of entries that are never erased

    def post(self, txn_id, moves):
        # moves example: {"user": -10000, "seller": 9700, "platform": 300}
        if sum(moves.values()) != 0:
            raise ValueError("ledger imbalance: entries do not sum to 0")
        for account, delta in moves.items():
            self.entries.append({"txn": txn_id, "acct": account,
                                 "delta": delta, "ts": time.time()})

    def balance(self, account) -> int:
        return sum(e["delta"] for e in self.entries if e["acct"] == account)

def route_payment(signed_contract, mandate):
    # Payment routing gate: one of autonomous execution / human confirmation / rejection
    body = signed_contract["body"]
    amount = body["offer"]["total"]
    seller = body["parties"]["seller"]
    if seller in mandate["blocked"]:
        return "reject"                # blocked category
    if amount <= mandate["auto_limit"] and seller in mandate["trusted"]:
        return "auto"                  # risk-proportional confirmation: small and trusted → auto
    return "confirm"                   # everything else asks a human

def settle_and_receipt(ledger, signed_contract):
    # Leave the W7/W11 contract as it is and add an event that references contract_id/hash.
    body = signed_contract["body"]
    if body["schema"] != "meshkit.transaction-contract/v1":
        raise ValueError("unsupported contract schema")
    if digest(body) != signed_contract["hash"]:
        raise ValueError("contract hash mismatch")
    amount = body["offer"]["total"]
    fee = round(amount * FEE_RATE)
    txn_id = body["contract_id"]
    ledger.post(txn_id, {"user": -amount,
                         "seller": amount - fee,
                         "platform": fee})
    receipt = {
        "schema": "meshkit.transaction-event/v1",
        "event": "settled",
        "contract_id": txn_id,
        "contract_hash": signed_contract["hash"],
        "amount": amount,
        "fee": fee,
        "settled_at": time.time(),
    }
    receipt["platform_auth_tag"] = auth_tag(receipt)
    return receipt

