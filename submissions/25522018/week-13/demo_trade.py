"""Generate one synthetic Week 13 negotiation -> settlement -> refund trace.

Usage: python demo_trade.py --output logs/my-run --approval auto
No network access, wallet, real customer or payment is involved.
"""
from __future__ import annotations
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
from mock_payment import (Ledger, authorize_route, canonical, digest, expected_moves,
                          make_receipt, route_payment, seal_contract, verify_receipt)


def timestamp() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class ChainLog:
    def __init__(self):
        self.records = []
        self.prev = "0" * 64

    def append(self, kind: str, data: dict) -> None:
        core = {"seq": len(self.records) + 1, "kind": kind,
                "data": copy.deepcopy(data), "prev_hash": self.prev}
        record = {**core, "record_hash": digest(core)}
        self.records.append(record)
        self.prev = record["record_hash"]

    def save(self, path: Path) -> None:
        # New file only. Never overwrite an existing trade record.
        with path.open("x", encoding="utf-8", newline="\n") as f:
            for row in self.records:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def make_demo_contract() -> dict:
    # This is deliberately a SYNTHETIC demonstration, not a copied Week 11 artifact.
    return {"schema": "meshkit.transaction-contract/v1",
            "contract_id": "w13-25522018-synthetic-001",
            "parties": {"buyer": "Demo User Agent", "seller": "Raksmey A2A Shop"},
            "offer": {"item": "Practice stationery set", "quantity": 1,
                      "unit_price": 4200, "total": 4200, "currency": "credits"},
            "terms": {"delivery": "Synthetic demo only; no physical fulfillment",
                      "refund": "Full simulated reversal in same mock ledger"}}


def generate(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(f"Refusing to replace existing evidence folder: {output}")
    output.mkdir(parents=True)
    log, ledger = ChainLog(), Ledger()
    messages = [
        {"from": "Demo User Agent", "text": "May I buy one practice stationery set for 4,200 credits?"},
        {"from": "Raksmey A2A Shop", "text": "Yes, one set at 4,200 credits in this mock scenario."},
        {"from": "Demo User Agent", "text": "Agreed for this simulated trade only."},
    ]
    log.append("negotiation", {"source": "synthetic-not-real-a2a", "messages": messages,
                               "agreement": "1 practice stationery set, 4,200 credits; simulated"})
    wrapper = seal_contract(make_demo_contract())
    log.append("contract", {"wrapper": wrapper})
    mandate = {"auto_limit": 5000, "trusted": ["Raksmey A2A Shop"],
               "blocked": ["Blocked Seller"]}
    decision = route_payment(wrapper, mandate)
    assert decision == "auto"  # no fake human approval in this demo
    assert authorize_route(decision) == "approved_auto"
    log.append("routing", {"mandate": mandate, "decision": decision,
                           "approval": "autonomous within explicit demonstration mandate"})
    log.append("state", {"from": None, "to": "created"})
    log.append("state", {"from": "created", "to": "paid", "payment": "mock-only"})
    amount = wrapper["body"]["offer"]["total"]
    fee, moves = expected_moves(amount)
    settlement_rows = ledger.post(wrapper["body"]["contract_id"], moves, "settlement")
    log.append("ledger", {"phase": "settlement", "entries": settlement_rows,
                          "balances": ledger.balances(), "sum": sum(ledger.balances().values())})
    settled = make_receipt(wrapper, timestamp(), "settled")
    verify_receipt(settled, wrapper, "settled")
    log.append("receipt", {"receipt": settled})
    log.append("state", {"from": "paid", "to": "settled"})
    before_refund = copy.deepcopy(ledger.entries)
    reversed_moves = {account: -value for account, value in moves.items()}
    refund_rows = ledger.post(wrapper["body"]["contract_id"], reversed_moves, "refund")
    assert ledger.entries[:len(before_refund)] == before_refund
    log.append("ledger", {"phase": "refund", "entries": refund_rows,
                          "balances": ledger.balances(), "sum": sum(ledger.balances().values())})
    refund = make_receipt(wrapper, timestamp(), "refunded")
    verify_receipt(refund, wrapper, "refunded")
    log.append("receipt", {"receipt": refund})
    log.append("state", {"from": "settled", "to": "refunded"})
    checks = {"settlement_zero_sum": sum(moves.values()) == 0,
              "refund_zero_sum": sum(reversed_moves.values()) == 0,
              "original_entries_preserved": ledger.entries[:len(before_refund)] == before_refund,
              "user_balance_back_to_zero": ledger.balance("user") == 0,
              "seller_balance_back_to_zero": ledger.balance("seller") == 0,
              "platform_balance_back_to_zero": ledger.balance("platform") == 0,
              "final_state": "refunded", "real_payment": False, "fee": fee}
    if not all(v for k, v in checks.items() if k not in ("final_state", "fee", "real_payment")):
        raise AssertionError("demo check failed")
    log.append("checks", checks)
    log.save(output / "trade.jsonl")
    return checks


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(generate(args.output), indent=2))
