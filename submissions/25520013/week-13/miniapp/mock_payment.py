"""Steps 3-5: routing gate, append-only ledger, state machine, settlement and refund events.

Adapted from the week-13 lab's mock_payment.py. Changes from the lab code:
- route_payment also checks allowed_targets, per_tx_max, the session total, the validity window
  and revocation from mandate.json, and returns the reasons with the decision.
- Ledger entries carry an entry id and the trade's real timestamp instead of time.time(), so the
  logs are reproducible.
- The fee is the Round 4 rule (ROUND4.md, Fees) instead of a flat 3%: with m = floor(P x bps / 10000),
  the buyer's wallet sends the shop P - m - network/2 and the market 2m. The other network/2 is gas
  that leaves the three accounts, so the user account is charged only what its wallet sent the two.
- A state machine (created -> pending -> settled -> refunded, cancel from created/pending)
  rejects any other transition.
- refund() appends the opposite entries under the same txn id; nothing is edited or deleted.
"""

import datetime as dt

from .common import digest, tag

ALLOWED = {
    "created": {"pending", "cancelled"},
    "pending": {"settled", "cancelled"},
    "settled": {"refunded"},
    "refunded": set(),
    "cancelled": set(),
}


class StateMachine:
    def __init__(self):
        self.state = {}

    def move(self, txn: str, to: str) -> dict:
        frm = self.state.get(txn)
        if frm is None:
            if to != "created":
                raise ValueError(f"{txn}: first state must be created, got {to}")
        elif to not in ALLOWED[frm]:
            raise ValueError(f"{txn}: illegal transition {frm} -> {to}")
        self.state[txn] = to
        return {"contract_id": txn, "from": frm, "to": to}


class Ledger:
    """Append-only. Balances are computed from entries, never stored."""

    def __init__(self):
        self.entries = []

    def post(self, txn: str, kind: str, moves: dict, ts: str) -> list:
        if sum(moves.values()) != 0:
            raise ValueError("ledger imbalance: entries do not sum to 0")
        ids = []
        for acct, delta in moves.items():
            entry = {
                "id": len(self.entries) + 1,
                "txn": txn,
                "kind": kind,
                "acct": acct,
                "delta": delta,
                "ts": ts,
            }
            self.entries.append(entry)
            ids.append(entry["id"])
        return ids

    def balance(self, acct: str) -> int:
        return sum(e["delta"] for e in self.entries if e["acct"] == acct)

    def balances(self, accts) -> dict:
        return {a: self.balance(a) for a in accts}

    def txn_totals(self, txn: str) -> dict:
        out = {}
        for e in self.entries:
            if e["txn"] == txn:
                out[e["acct"]] = out.get(e["acct"], 0) + e["delta"]
        return out

    def all_balances(self) -> dict:
        return self.balances(dict.fromkeys(e["acct"] for e in self.entries))

    def total(self) -> int:
        return sum(e["delta"] for e in self.entries)


def route_payment(
    signed_contract: dict, mandate: dict, spent_so_far: int, now_iso: str
) -> dict:
    """Return {"decision": auto|confirm|reject, "reasons": [...], "checks": {...}}."""
    body = signed_contract["body"]
    amount = body["offer"]["total"]
    seller = body["parties"]["seller"]
    now = dt.datetime.fromisoformat(now_iso)
    checks = {
        "not_revoked": not mandate["revoked"],
        "within_validity": dt.datetime.fromisoformat(mandate["valid_from"])
        <= now
        <= dt.datetime.fromisoformat(mandate["expires_at"]),
        "seller_not_blocked": seller not in mandate["blocked"],
        "seller_in_allowed_targets": seller in mandate["allowed_targets"],
        "amount_le_per_tx_max": amount <= mandate["per_tx_max"],
        "session_total_ok": spent_so_far + amount <= mandate["session_total_limit"],
        "amount_le_auto_limit": amount <= mandate["auto_limit"],
        "seller_trusted": seller in mandate["trusted"],
    }
    hard = [
        "not_revoked",
        "within_validity",
        "seller_not_blocked",
        "seller_in_allowed_targets",
        "amount_le_per_tx_max",
        "session_total_ok",
    ]
    failed = [k for k in hard if not checks[k]]
    if failed:
        decision, reasons = "reject", [f"failed: {k}" for k in failed]
    elif checks["amount_le_auto_limit"] and checks["seller_trusted"]:
        decision, reasons = "auto", ["amount <= auto_limit", "seller in trusted"]
    else:
        decision = "confirm"
        reasons = []
        if not checks["amount_le_auto_limit"]:
            reasons.append("amount > auto_limit")
        if not checks["seller_trusted"]:
            reasons.append("seller not in trusted")
    return {
        "decision": decision,
        "reasons": reasons,
        "checks": checks,
        "amount": amount,
        "seller": seller,
        "spent_so_far": spent_so_far,
        "mandate_id": mandate["mandate_id"],
        "mandate_hash": digest(mandate),
        "evaluated_at": now_iso,
    }


def fee_rule(price: int, terms: dict) -> dict:
    m = price * terms["market_fee_bps"] // 10000
    half = terms["network_fee_credits"] // 2
    return {"m": m, "shop_fee": m + half, "buyer_fee": m + half, "market_fee": 2 * m, "network_fee_half": half}


def _event(platform_key: str, **fields) -> dict:
    event = {"schema": "meshkit.transaction-event/v1", **fields}
    event["platform_auth_tag"] = tag(platform_key, event)
    return event


def settle_and_receipt(ledger: Ledger, sm: StateMachine, signed_contract: dict, platform_key: str, ts: str, evidence: dict):
    """Post user -(seller credit + market fee), seller +(P - shop_fee), platform +market_fee."""
    body = signed_contract["body"]
    if body["schema"] != "meshkit.transaction-contract/v1":
        raise ValueError("unsupported contract schema")
    if digest(body) != signed_contract["hash"]:
        raise ValueError("contract hash mismatch")
    amount = body["offer"]["total"]
    fees = fee_rule(amount, body["terms"])
    seller_credit = amount - fees["shop_fee"]
    txn = body["contract_id"]
    p = body["parties"]
    moves = {p["buyer"]: -(seller_credit + fees["market_fee"]), p["seller"]: seller_credit, p["platform"]: fees["market_fee"]}
    ids = ledger.post(txn, "payment", moves, ts)
    transition = sm.move(txn, "settled")
    event = _event(
        platform_key,
        event="settled",
        contract_id=txn,
        contract_hash=signed_contract["hash"],
        amount=amount,
        fee=fees["market_fee"],
        fee_breakdown=fees,
        state_from=transition["from"],
        state_to=transition["to"],
        ledger_entry_ids=ids,
        external_evidence=evidence,
        mock=False,
        occurred_at=ts,
    )
    return ids, transition, event


def refund(ledger: Ledger, sm: StateMachine, signed_contract: dict, settled_event: dict, platform_key: str, reason: str, ts: str):
    """Mock refund: append the exact opposite of the payment entries under the same txn id, settled -> refunded."""
    body = signed_contract["body"]
    txn = body["contract_id"]
    orig = [e for e in ledger.entries if e["id"] in settled_event["ledger_entry_ids"]]
    ids = ledger.post(txn, "refund", {e["acct"]: -e["delta"] for e in orig}, ts)
    transition = sm.move(txn, "refunded")
    event = _event(
        platform_key,
        event="refunded",
        contract_id=txn,
        contract_hash=signed_contract["hash"],
        amount=settled_event["amount"],
        fee=settled_event["fee"],
        state_from=transition["from"],
        state_to=transition["to"],
        ledger_entry_ids=ids,
        refund_of=digest(settled_event),
        reason=reason,
        mock=True,
        occurred_at=ts,
    )
    return ids, transition, event
