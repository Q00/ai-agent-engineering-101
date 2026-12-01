"""One command reproduces both logs: uv run python run.py --yes

Writes logs/e2e.jsonl (two trades, each: agreement -> contract -> routing -> ledger -> event)
and logs/refund.jsonl (a refund of trade 2, chained onto the last hash of e2e.jsonl).
Without --yes, the human-confirm step asks on the console (y/n).
"""

import argparse
import datetime as dt
import random

from miniapp.common import ROOT, Clock, demo_keys, digest, load_json
from miniapp.contract import seal
from miniapp.mock_payment import (
    Ledger,
    StateMachine,
    refund,
    route_payment,
    settle_and_receipt,
)
from miniapp.negotiation import negotiate
from miniapp.record import Recorder

SEED = 13
START = "2026-11-30T10:00:00+09:00"
BUYER = "user:25520013"

TRADES = [
    {
        "seller": "seller:mako-mart",
        "item": {"sku": "egg-30", "name": "계란 30구", "qty": 1},
        "list_price": 9800,
        "seller_floor": 8600,
        "buyer_open": 7900,
        "buyer_max": 9500,
        "refund_window_hours": 24,
    },
    {
        "seller": "seller:hanbat-appliance",
        "item": {"sku": "rice-cooker-6", "name": "전기밥솥 6인용", "qty": 1},
        "list_price": 129000,
        "seller_floor": 112000,
        "buyer_open": 98000,
        "buyer_max": 125000,
        "refund_window_hours": 72,
    },
]
REFUND_TRADE = 2
REFUND_REASON = "전원이 들어오지 않음(초기 불량), 보증 72시간 안에 반품 요청"


def ask_human(prompt: str, auto_yes: bool) -> dict:
    if auto_yes:
        return {
            "prompt": prompt,
            "answer": "y",
            "channel": "--yes flag (non-interactive run)",
        }
    answer = input(prompt + " [y/n] ").strip().lower()[:1] or "n"
    return {"prompt": prompt, "answer": answer, "channel": "console input()"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--yes", action="store_true", help="answer y at the human-confirm point"
    )
    args = ap.parse_args()

    rng = random.Random(SEED)
    clock = Clock(START, rng)
    mandate = load_json("mandate.json")
    keys = demo_keys()
    ledger, sm = Ledger(), StateMachine()
    rec = Recorder(ROOT / "logs" / "e2e.jsonl")
    rec.append(
        "0",
        "run-meta",
        {
            "seed": SEED,
            "clock_start": START,
            "generator": "run.py",
            "mandate_hash": digest(mandate),
            "contract_schema_hash": digest(
                load_json("schemas/transaction-contract.v1.schema.json")
            ),
            "event_schema_hash": digest(
                load_json("schemas/transaction-event.v1.schema.json")
            ),
            "demo_keys_hash": digest(keys),
            "llm_calls": 0,
            "note": "stand-in mini-app: rule-based seeded agents, mock in-memory ledger, no real money, no testnet",
        },
    )

    contracts, events = {}, {}
    for n, t in enumerate(TRADES, start=1):
        s = f"T{n}"
        print(f"== trade {n}: {t['item']['name']} from {t['seller']}")
        agreement = negotiate(
            rng,
            clock,
            buyer=BUYER,
            seller=t["seller"],
            item=t["item"],
            list_price=t["list_price"],
            seller_floor=t["seller_floor"],
            buyer_open=t["buyer_open"],
            buyer_max=t["buyer_max"],
        )
        if agreement is None:
            rec.append(f"{s}.1", "no-deal", {"seller": t["seller"], "item": t["item"]})
            print("   no deal")
            continue
        rec.append(f"{s}.1", "negotiation-agreement", agreement)
        print(
            f"   (1) agreed {agreement['agreed_total']:,} credits after {agreement['rounds']} bids"
        )

        wrapper = seal(agreement, mandate, keys, clock.tick(), t["refund_window_hours"])
        cid = wrapper["body"]["contract_id"]
        contracts[n] = wrapper
        rec.append(f"{s}.2", "transaction-contract", wrapper)
        rec.append(f"{s}.2", "state", sm.move(cid, "created"))
        print(f"   (2) contract {cid} hash {wrapper['hash'][:16]}...")

        spent = sum(
            c["body"]["offer"]["total"]
            for k, c in contracts.items()
            if k in events and sm.state[c["body"]["contract_id"]] == "settled"
        )
        routing = route_payment(wrapper, mandate, spent, clock.tick())
        rec.append(f"{s}.3", "routing", routing)
        print(f"   (3) routing: {routing['decision']} {routing['reasons']}")
        if routing["decision"] == "reject":
            rec.append(f"{s}.3", "state", sm.move(cid, "cancelled"))
            continue
        if routing["decision"] == "confirm":
            confirm = ask_human(
                f"{t['seller']}에게 {routing['amount']:,} credits 결제를 승인합니까? 사유: {', '.join(routing['reasons'])} 불충족",
                args.yes,
            )
            confirm["at"] = clock.tick()
            rec.append(f"{s}.3", "human-confirm", confirm)
            print(f"       human confirm: {confirm['answer']} via {confirm['channel']}")
            if confirm["answer"] != "y":
                rec.append(f"{s}.3", "state", sm.move(cid, "cancelled"))
                continue
        rec.append(f"{s}.3", "state", sm.move(cid, "pending"))

        ids, _, event = settle_and_receipt(
            ledger, sm, wrapper, keys["platform"], clock.tick()
        )
        new = [e for e in ledger.entries if e["id"] in ids]
        rec.append(
            f"{s}.4",
            "ledger",
            {
                "contract_id": cid,
                "new_entries": new,
                "new_entries_sum": sum(e["delta"] for e in new),
                "all_entries": [dict(e) for e in ledger.entries],
                "contract_account_totals": ledger.txn_totals(cid),
                "contract_account_totals_sum": sum(ledger.txn_totals(cid).values()),
                "balances_all_accounts": ledger.all_balances(),
                "balances_all_accounts_sum": sum(ledger.all_balances().values()),
            },
        )
        print(
            f"   (4) contract entries {ledger.txn_totals(cid)} sum {sum(ledger.txn_totals(cid).values())};"
            f" all balances {ledger.all_balances()} sum {sum(ledger.all_balances().values())}"
        )
        events[n] = event
        rec.append(f"{s}.5", "transaction-event", event)
        print(f"   (5) event {event['event']} tag {event['platform_auth_tag'][:16]}...")

    rec.append(
        "end",
        "summary",
        {
            "states": dict(sm.state),
            "ledger_total": ledger.total(),
            "entries": len(ledger.entries),
        },
    )
    rec.write()
    print(
        f"wrote {rec.path.relative_to(ROOT)} ({len(rec.lines)} records, last hash {rec.prev[:16]}...)"
    )

    # ---- refund of one settled trade, chained onto e2e.jsonl ----
    wrapper, settled = contracts[REFUND_TRADE], events[REFUND_TRADE]
    cid = wrapper["body"]["contract_id"]
    p = wrapper["body"]["parties"]
    first_id = min(settled["ledger_entry_ids"])
    before = {
        a: sum(
            e["delta"] for e in ledger.entries if e["acct"] == a and e["id"] < first_id
        )
        for a in (p["buyer"], p["seller"])
    }
    rr = Recorder(ROOT / "logs" / "refund.jsonl", prev_hash=rec.prev, start_seq=rec.seq)
    requested_at = clock.tick()
    window_end = dt.datetime.fromisoformat(settled["occurred_at"]) + dt.timedelta(
        hours=wrapper["body"]["terms"]["refund_window_hours"]
    )
    rr.append(
        "R1",
        "refund-request",
        {
            "contract_id": cid,
            "contract_hash": wrapper["hash"],
            "settled_event_hash": digest(settled),
            "requested_by": p["buyer"],
            "reason": REFUND_REASON,
            "requested_at": requested_at,
            "within_refund_window": dt.datetime.fromisoformat(requested_at)
            <= window_end,
            "balances_before_original_trade": before,
        },
    )
    n_before = len(ledger.entries)
    ids, _, revent = refund(
        ledger, sm, wrapper, settled, keys["platform"], REFUND_REASON, clock.tick()
    )
    new = [e for e in ledger.entries if e["id"] in ids]
    rr.append(
        "R2",
        "ledger",
        {
            "contract_id": cid,
            "entries_before_refund": n_before,
            "new_entries": new,
            "new_entries_sum": sum(e["delta"] for e in new),
            "all_entries": [dict(e) for e in ledger.entries],
            "contract_account_totals": ledger.txn_totals(cid),
            "contract_account_totals_sum": sum(ledger.txn_totals(cid).values()),
            "balances_all_accounts": ledger.all_balances(),
            "balances_all_accounts_sum": sum(ledger.all_balances().values()),
        },
    )
    rr.append("R3", "transaction-event", revent)
    after = {a: ledger.balance(a) for a in (p["buyer"], p["seller"])}
    ok = after == before
    line = (
        f"CHECK seller {after[p['seller']]} == {before[p['seller']]} and user {after[p['buyer']]} == {before[p['buyer']]}"
        f" (after refund == before original trade) -> {'OK' if ok else 'FAIL'}"
    )
    rr.append(
        "R4",
        "balance-check",
        {"before": before, "after": after, "ok": ok, "line": line},
    )
    try:
        sm.move(cid, "refunded")
        second = "accepted"
    except ValueError as err:
        second = str(err)
    rr.append("R5", "second-refund-attempt", {"contract_id": cid, "result": second})
    rr.write()
    print(
        f"refund: entries {n_before} -> {len(ledger.entries)}, new sum {sum(e['delta'] for e in new)}, ledger total {ledger.total()}"
    )
    print(line)
    print(f"second refund attempt: {second}")
    print(
        f"wrote {rr.path.relative_to(ROOT)} ({len(rr.lines)} records, last hash {rr.prev[:16]}...)"
    )


if __name__ == "__main__":
    main()
