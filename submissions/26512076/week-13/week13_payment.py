"""Week 13 simulated payments. Pass the team app's accepted offer and W11 wrapper."""

import argparse
from copy import deepcopy
import hashlib
import hmac
import json
from pathlib import Path
import time

ACCOUNTS = ("user", "seller", "platform")
CONTRACT_SCHEMA = "meshkit.transaction-contract/v1"
EVENT_SCHEMA = "meshkit.transaction-event/v1"
# Public teaching key, matching the Week 13 handout. It authenticates the demo
# events for replay but does not attest to a real platform or counterparty.
DEMO_PLATFORM_KEY = b"meshkit-demo-key"


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def contract_body(contract):
    body = contract["body"]
    check(body["schema"] == CONTRACT_SCHEMA, "Unsupported contract schema")
    check(isinstance(body["contract_id"], str) and body["contract_id"], "Missing contract ID")
    check(hashlib.sha256(canonical(body)).hexdigest() == contract["hash"], "Contract hash mismatch")
    check(isinstance(contract["auth_tags"], dict) and contract["auth_tags"], "Missing W11 auth tags")
    total = body["offer"]["total"]
    check(type(total) is int and total > 0, "Expected a positive integer total")
    check(isinstance(body["parties"]["seller"], str) and body["parties"]["seller"], "Missing seller")
    return body


def route(body, mandate):
    seller, amount = body["parties"]["seller"], body["offer"]["total"]
    limit = mandate["auto_limit"]
    check(type(limit) is int and limit >= 0, "Invalid mandate auto_limit")
    for field in ("trusted", "blocked"):
        check(isinstance(mandate[field], list) and all(isinstance(s, str) for s in mandate[field]),
              f"Invalid mandate {field}")
    if seller in mandate["blocked"]:
        return "reject"
    if seller in mandate["trusted"] and amount <= limit:
        return "auto"
    return "confirm"


def signed_event(event):
    event = dict(event)
    event["schema"] = EVENT_SCHEMA
    event["platform_auth_tag"] = hmac.new(DEMO_PLATFORM_KEY, canonical(event), hashlib.sha256).hexdigest()
    return event


def verify_platform_event(event):
    unsigned = {key: value for key, value in event.items() if key != "platform_auth_tag"}
    expected = signed_event(unsigned)
    check(event == expected, "Wrong platform event or authentication tag")


def posting(contract_id, moves):
    check(sum(moves.values()) == 0, "Unbalanced ledger posting")
    return [{"txn": contract_id, "acct": account, "delta": moves[account]} for account in ACCOUNTS]


def balances(entries):
    return {acct: sum(e["delta"] for e in entries if e["acct"] == acct) for acct in ACCOUNTS}


def settlement_moves(total):
    # Same rounding and fee as the course's mock_payment.py.
    fee = round(total * 0.03)
    return fee, {"user": -total, "seller": total - fee, "platform": fee}


class PaymentLog:
    """One trade and optional refund. Existing ledger entries are only appended."""

    def __init__(self, output):
        self.output = Path(output)
        # A new transaction gets a new file.
        with self.output.open("x", encoding="utf-8"):
            pass
        self.entries = []
        self.settled = None
        self.refunded = False

    def append(self, stage, **fields):
        row = {"stage": stage, "ts": time.time(), **fields}
        with self.output.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")

    def settle(self, agreement, contract, mandate, *, verify_w11, confirm=None):
        """verify_w11 is the team's existing W11 wrapper verifier, returning True on success."""
        check(self.settled is None, "Already settled")
        contract, agreement, mandate = map(deepcopy, (contract, agreement, mandate))
        body = contract_body(contract)
        check(verify_w11(contract) is True, "W11 wrapper authentication failed")
        check(agreement["offer"] == body["offer"], "Accepted offer does not match the contract")
        check(agreement["seller"] == body["parties"]["seller"], "Accepted seller does not match")
        decision = route(body, mandate)
        self.append("negotiation", agreement=agreement)
        self.append("contract", wrapper=contract)
        approved = decision == "auto" or (decision == "confirm" and confirm is not None and confirm() is True)
        self.append("routing", decision=decision, mandate=mandate, approved=approved,
                    approved_by="human" if decision == "confirm" and approved else None)
        if not approved:
            return False
        txn_id, total = body["contract_id"], body["offer"]["total"]
        fee, moves = settlement_moves(total)
        self.append("payment", state="paid", contract_id=txn_id, amount=total)
        entries = posting(txn_id, moves)
        self.entries.extend(entries)
        snapshot = balances(self.entries)
        self.append("settlement", entries=entries, balances=snapshot, balance_sum=sum(snapshot.values()))
        self.settled = signed_event({"event": "settled", "contract_id": txn_id,
                                     "contract_hash": contract["hash"], "amount": total,
                                     "fee": fee, "settled_at": time.time()})
        verify_platform_event(self.settled)
        self.append("event", event=self.settled)
        return True

    def refund(self):
        check(self.settled is not None and not self.refunded, "Requires one unrefunded settlement")
        original = self.settled
        inverse = {entry["acct"]: -entry["delta"] for entry in self.entries}
        entries = posting(original["contract_id"], inverse)
        self.entries.extend(entries)
        after = balances(self.entries)
        restored = after == dict.fromkeys(ACCOUNTS, 0)
        check(restored, "Refund did not restore opening balances")
        self.append("refund", state="refunded", entries=entries, balances=after, balance_sum=sum(after.values()),
                    check="user_after == user_before; seller_after == seller_before; platform_after == platform_before")
        event = signed_event({"event": "refunded", "contract_id": original["contract_id"],
                              "contract_hash": original["contract_hash"], "amount": original["amount"],
                              "fee": original["fee"], "refunded_at": time.time()})
        verify_platform_event(event)
        self.append("event", event=event)
        self.refunded = True


def replay(path):
    """Verify the W13 stages and event tags. W11 party tags use the team's verifier."""
    with Path(path).open(encoding="utf-8") as source:
        rows = [json.loads(line) for line in source]
    stages = ["negotiation", "contract", "routing", "payment", "settlement", "event"]
    with_refund = len(rows) == 8
    check([row["stage"] for row in rows] == stages + (["refund", "event"] if with_refund else []),
          "Wrong or incomplete stage sequence")
    agreement, wrapper, routing, payment, settlement, receipt = rows[:6]
    contract = wrapper["wrapper"]
    body = contract_body(contract)
    txn_id, total = body["contract_id"], body["offer"]["total"]
    check(agreement["agreement"]["offer"] == body["offer"] and
          agreement["agreement"]["seller"] == body["parties"]["seller"], "Agreement mismatch")
    decision = route(body, routing["mandate"])
    check(routing["decision"] == decision and routing["approved"] is True and
          (decision == "auto" or (decision == "confirm" and routing["approved_by"] == "human")),
          "Unapproved payment")
    check(payment["state"] == "paid" and payment["amount"] == total and
          payment["contract_id"] == txn_id, "Payment mismatch")
    fee, moves = settlement_moves(total)
    entries = posting(txn_id, moves)
    check(settlement["entries"] == entries and settlement["balances"] == balances(entries)
          and settlement["balance_sum"] == 0, "Settlement ledger mismatch")
    events = [("settled", receipt["event"])]
    if with_refund:
        refund = rows[6]
        inverse = posting(txn_id, {account: -delta for account, delta in moves.items()})
        check(refund["state"] == "refunded" and refund["entries"] == inverse and
              refund["balances"] == balances(entries + inverse) == dict.fromkeys(ACCOUNTS, 0)
              and refund["balance_sum"] == 0, "Refund reversal mismatch")
        events.append(("refunded", rows[7]["event"]))
    for kind, event in events:
        verify_platform_event(event)
        check(event["event"] == kind and event["contract_id"] == txn_id and
              event["contract_hash"] == contract["hash"] and event["amount"] == total and
              event["fee"] == fee, "Event does not match the contract and ledger")
    return "PASS: settlement and append-only refund" if with_refund else "PASS: settlement"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("log", help="Replay a completed trade log in JSON Lines format")
    print(replay(parser.parse_args().log))
