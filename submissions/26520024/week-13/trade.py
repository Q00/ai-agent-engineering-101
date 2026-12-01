"""Week 13: one trade from the negotiation to the settlement event, and its refund.

    python trade.py run --negotiation negotiation.json [--confirm y|n] [--out logs]
    python trade.py refund --record logs/trade-<contract_id>.jsonl [--reason "..."]

run:    negotiation -> agreement -> contract wrapper -> routing (mandate.json) -> settlement on the mock ledger ->
        meshkit.transaction-event/v1 "settled". Every step is appended to one record file (record.py).
refund: appends the reversing ledger entries under the same contract id and a "refunded" event to that same file.
        Nothing in the file is changed or removed.
The payment layer is the lecture's mock_payment.py, unchanged. No real money moves and nothing here talks to the
Round 4 market or to the running shop.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import contract as C
import mock_payment as M
import record as R

HERE = Path(__file__).resolve().parent
ACCOUNTS = ("user", "seller", "platform")


def ledger_of(rows):
    """The mock ledger rebuilt from the ledger entries a record holds (balances are sums of entries, never stored)."""
    led = M.Ledger()
    for e in rows:
        if e["type"] in ("settlement", "refund_settlement"):
            led.entries.extend(e["data"]["ledger_entries"])
    return led


def balances(led):
    return {a: led.balance(a) for a in ACCOUNTS}


def agreement_of(neg):
    """The agreement stated in the negotiation file, checked against its turns: the agreed price and the item's name
    must both have been said in the conversation, and the last word must be the buyer's acceptance."""
    a, turns = neg["agreement"], neg["turns"]
    said = " ".join(t["text"] for t in turns)
    price = f"{int(a['total']):,}"
    if price not in said and str(int(a["total"])) not in said:
        raise ValueError(f"the agreed total {price} was never said in the negotiation")
    if a["item"]["name"][:6] not in said and a["item"].get("short", "\0") not in said:
        raise ValueError("the agreed item was never named in the negotiation")
    if turns[int(a["accepted_in_turn"])]["from"] != neg["buyer"]:
        raise ValueError("accepted_in_turn must point at a turn of the buyer")
    return {"buyer": neg["buyer"], "seller": neg["seller"], "item": a["item"], "total": int(a["total"]),
            "currency": a.get("currency", "credits"), "agreed_at": a["agreed_at"],
            "offered_in_turn": a["offered_in_turn"], "accepted_in_turn": a["accepted_in_turn"]}


def run(negotiation_file, mandate_file, out_dir, confirm=None, ask=input):
    t0 = time.time()
    neg = json.loads(Path(negotiation_file).read_text(encoding="utf-8"))
    mandate = json.loads(Path(mandate_file).read_text(encoding="utf-8"))
    agreement = agreement_of(neg)
    wrapper = C.build_contract(agreement, neg["turns"])
    cid = wrapper["body"]["contract_id"]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"trade-{cid}-{time.strftime('%Y%m%dT%H%M%S')}.jsonl"

    R.append(path, "negotiation", {"channel": neg.get("channel"), "buyer": neg["buyer"], "seller": neg["seller"],
                                   "source": neg.get("source"), "turns": neg["turns"]}, "negotiated")
    R.append(path, "agreement", agreement, "negotiated")
    R.append(path, "contract", wrapper, "contracted")

    decision = M.route_payment(wrapper, mandate)                      # the lecture's gate: auto / confirm / reject
    routing = {"mandate": mandate, "amount": wrapper["body"]["offer"]["total"],
               "seller": wrapper["body"]["parties"]["seller"], "decision": decision}
    if decision == "reject":
        R.append(path, "routing", routing, "rejected")
        return path, "rejected"
    if decision == "confirm":
        answer = confirm if confirm is not None else ask(
            f"[confirm] pay {routing['amount']:,} to {routing['seller']} for contract {cid}? (y/n) ").strip().lower()
        routing["confirmation"] = {"by": "human", "answer": answer, "asked_because":
                                   "over auto_limit" if routing["amount"] > mandate["auto_limit"] else "seller not trusted"}
        if answer != "y":
            R.append(path, "routing", routing, "rejected")
            return path, "rejected"
    R.append(path, "routing", routing, "authorized")

    led = M.Ledger()
    before = balances(led)
    receipt = M.settle_and_receipt(led, wrapper)                      # checks schema and hash, posts, makes the event
    total = sum(e["delta"] for e in led.entries)
    if total != 0:
        raise RuntimeError("ledger out of balance")
    R.append(path, "settlement", {"txn": cid, "ledger_entries": led.entries, "balances_before": before,
                                  "balances_after": balances(led), "sum_of_entries": total}, "settled")
    tag = receipt["platform_auth_tag"]
    if M.auth_tag({k: v for k, v in receipt.items() if k != "platform_auth_tag"}) != tag:
        raise RuntimeError("the platform tag of the event does not verify")
    if receipt["contract_id"] != cid or receipt["contract_hash"] != wrapper["hash"]:
        raise RuntimeError("the event does not point at the contract")
    R.append(path, "event", receipt, "settled")
    R.append(path, "run", {"seconds": round(time.time() - t0, 3), "result": "settled"}, "settled")
    return path, "settled"


def refund(record_file, reason="buyer asked for a refund"):
    """The reverse of the settlement, added to the same record: {"user": +amount, "seller": -(amount - fee),
    "platform": -fee} under the same contract id, then a "refunded" event. The settlement lines stay as they are."""
    rows = R.read(record_file)
    if not rows or rows[-1]["state"] != "settled":
        raise ValueError(f"only a settled trade can be refunded (state: {rows[-1]['state'] if rows else None})")
    wrapper = next(e["data"] for e in rows if e["type"] == "contract")
    settled = next(e["data"] for e in rows if e["type"] == "event" and e["data"]["event"] == "settled")
    first = next(e["data"] for e in rows if e["type"] == "settlement")
    cid, amount, fee = wrapper["body"]["contract_id"], settled["amount"], settled["fee"]
    led = ledger_of(rows)
    n = len(led.entries)
    led.post(cid, {"user": +amount, "seller": -(amount - fee), "platform": -fee})   # raises unless the moves sum to 0
    after, total = balances(led), sum(e["delta"] for e in led.entries)
    check = (f"after refund: seller {after['seller']} == before trade {first['balances_before']['seller']}, "
             f"user {after['user']} == before trade {first['balances_before']['user']}: "
             f"{after['seller'] == first['balances_before']['seller'] and after['user'] == first['balances_before']['user']}")
    R.append(record_file, "refund_settlement", {"txn": cid, "reason": reason, "ledger_entries": led.entries[n:],
                                                "balances_after": after, "sum_of_entries": total, "check": check},
             "refunded")
    event = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": cid,
             "contract_hash": wrapper["hash"], "amount": amount, "fee": fee, "refunds_event": "settled",
             "refunded_at": time.time()}
    event["platform_auth_tag"] = M.auth_tag(event)
    R.append(record_file, "event", event, "refunded")
    return check


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--negotiation", required=True)
    r.add_argument("--mandate", default=str(HERE / "mandate.json"))
    r.add_argument("--out", default=str(HERE / "logs"))
    r.add_argument("--confirm", choices=["y", "n"], help="the person's answer when the gate says confirm")
    f = sub.add_parser("refund")
    f.add_argument("--record", required=True)
    f.add_argument("--reason", default="buyer asked for a refund")
    a = ap.parse_args()
    if a.cmd == "run":
        path, result = run(a.negotiation, a.mandate, a.out, a.confirm)
        print(f"{result}: {path}")
    else:
        print(refund(a.record, a.reason))
