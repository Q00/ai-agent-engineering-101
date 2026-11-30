"""Independent third-party verification using only the JSONL, code and demo keys."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from mock_payment import (Ledger, digest, expected_moves, route_payment,
                          validate_contract, verify_receipt)

ORDER = ["negotiation", "contract", "routing", "state", "state", "ledger", "receipt",
         "state", "ledger", "receipt", "state", "checks"]


def verify(path: Path) -> dict:
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]
    if [r["kind"] for r in rows] != ORDER:
        raise ValueError("event ordering or count invalid")
    prev = "0" * 64
    for index, r in enumerate(rows, 1):
        core = {k: r[k] for k in ("seq", "kind", "data", "prev_hash")}
        if r["seq"] != index or r["prev_hash"] != prev or digest(core) != r["record_hash"]:
            raise ValueError(f"record integrity failure at event {index}")
        prev = r["record_hash"]
    negotiation = rows[0]["data"]
    source = negotiation.get("source")
    if source not in ("synthetic-not-real-a2a", "week07-local-a2a-replay"):
        raise ValueError("unexpected provenance")
    wrapper = rows[1]["data"]["wrapper"]
    validate_contract(wrapper)
    if source == "week07-local-a2a-replay":
        from week07_bridge import parse_week07, make_replay_contract
        parsed = parse_week07(negotiation["source_excerpt"])
        if parsed != negotiation.get("parsed") or wrapper["body"] != make_replay_contract(parsed):
            raise ValueError("Week 07 A2A source does not match demo contract")
        if rows[1]["data"].get("notice") != "New demo contract, not original Week 07/11 signed canonical wrapper":
            raise ValueError("misleading Week 07 contract provenance")
    decision = route_payment(wrapper, rows[2]["data"]["mandate"])
    if decision != "auto" or rows[2]["data"]["decision"] != decision:
        raise ValueError("routing violation")
    states = [rows[i]["data"] for i in (3, 4, 7, 10)]
    if [(x["from"], x["to"]) for x in states] != [
        (None, "created"), ("created", "paid"), ("paid", "settled"),
        ("settled", "refunded")]:
        raise ValueError("invalid state machine transitions")
    txn = wrapper["body"]["contract_id"]
    amt = wrapper["body"]["offer"]["total"]
    fee, moves = expected_moves(amt)
    ledger = Ledger()
    for event_idx, phase, expected in ((5, "settlement", moves),
                                       (8, "refund", {k: -v for k,v in moves.items()})):
        data = rows[event_idx]["data"]
        if data["phase"] != phase:
            raise ValueError("wrong ledger phase")
        expected_rows = ledger.post(txn, expected, phase)
        if data["entries"] != expected_rows or data["balances"] != ledger.balances():
            raise ValueError("ledger entries do not match expected transaction")
        if data["sum"] != 0 or sum(ledger.balances().values()) != 0:
            raise ValueError("unbalanced ledger")
    for idx, event in ((6, "settled"), (9, "refunded")):
        verify_receipt(rows[idx]["data"]["receipt"], wrapper, event)
    check = rows[-1]["data"]
    if (check["fee"] != fee or check["real_payment"] is not False or
        check["final_state"] != "refunded" or any(ledger.balances().values()) or
        not all(check[k] is True for k in (
            "settlement_zero_sum", "refund_zero_sum", "original_entries_preserved",
            "user_balance_back_to_zero", "seller_balance_back_to_zero",
            "platform_balance_back_to_zero"))):
        raise ValueError("final checks invalid")
    return {"verification": "PASS", "records": len(rows), "contract_id": txn,
            "contract_hash": wrapper["hash"], "settlement_entries": 3,
            "refund_entries": 3, "final_balances": ledger.balances(),
            "state": "refunded", "real_payment": False}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("trade_jsonl", type=Path)
    args = p.parse_args()
    print(json.dumps(verify(args.trade_jsonl), indent=2))
