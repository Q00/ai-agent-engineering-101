"""One command reproduces both logs from source/: uv run python run.py

Writes logs/e2e.jsonl (the real lee-sungsoo trade, ledger seq 30062: agreement -> contract -> routing
-> mock three-account settlement -> event with the real ledger seq and tx hashes) and logs/refund.jsonl
(a mock refund of that trade, chained onto the last hash of e2e.jsonl). No randomness is used.
If routing says confirm, the console asks y/n; --yes answers y and is logged as a flag, not a person.
"""

import argparse

from miniapp import agreement as agreement_mod
from miniapp import source
from miniapp.common import ROOT, demo_keys, digest, file_digest, kst, load_json
from miniapp.contract import seal
from miniapp.mock_payment import (
    Ledger,
    StateMachine,
    refund,
    route_payment,
    settle_and_receipt,
)
from miniapp.record import Recorder

REFUND_DELAY_S = 3600  # mock refund request one hour after the real settlement, inside the 24 h warranty
REFUND_REASON = "모의 환불(과제 제출물 2): 실제 환불 요청이나 송금은 없었다"


def ask_human(prompt: str, auto_yes: bool) -> dict:
    if auto_yes:
        return {"prompt": prompt, "answer": "y", "channel": "--yes flag (not a person)"}
    answer = input(prompt + " [y/n] ").strip().lower()[:1] or "n"
    return {
        "prompt": prompt,
        "answer": answer,
        "channel": "console input() by a person",
    }


def ledger_payload(ledger, cid, new):
    totals = ledger.txn_totals(cid)
    return {
        "contract_id": cid,
        "new_entries": new,
        "new_entries_sum": sum(e["delta"] for e in new),
        "all_entries": [dict(e) for e in ledger.entries],
        "contract_account_totals": totals,
        "contract_account_totals_sum": sum(totals.values()),
        "balances_all_accounts": ledger.all_balances(),
        "balances_all_accounts_sum": sum(ledger.all_balances().values()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--yes",
        action="store_true",
        help="answer y if routing asks for confirmation (logged as a flag)",
    )
    args = ap.parse_args()

    src = source.load()
    mandate = load_json("mandate.json")
    keys = demo_keys()
    ledger, sm = Ledger(), StateMachine()
    rec = Recorder(ROOT / "logs" / "e2e.jsonl")
    rec.append(
        "0",
        "run-meta",
        {
            "generator": "run.py",
            "randomness": "none",
            "llm_calls": 0,
            "mini_app": "Round 4 kit shop lee-sungsoo (agent + A2A endpoint + app/ in one process), labpc WSL ~/r4-v1/agent",
            "source_files": {f: file_digest(f) for f in source.SOURCE_FILES},
            "mandate_hash": digest(mandate),
            "contract_schema_hash": digest(
                load_json("schemas/transaction-contract.v1.schema.json")
            ),
            "event_schema_hash": digest(
                load_json("schemas/transaction-event.v1.schema.json")
            ),
            "demo_keys_hash": digest(keys),
            "real": "conversation, signed checkout, market ledger order/settle events, both on-chain transfers",
            "mock": "contract wrapper and its HMAC tags, mandate and routing, three-account ledger, platform tag, refund",
        },
    )

    ag = agreement_mod.build(src)
    rec.append("T1.1", "negotiation-agreement", ag)
    sig = ag["signature"]
    print(
        f"(1) {ag['buyer']} <- {ag['seller']}: {ag['agreed_total']:,} credits, checkout {ag['checkout_hash'][:12]}..."
    )
    print(
        f"    EIP-191 signer {sig['recovered_signer']} vs shop {sig['shop_address']}: {'valid' if sig['valid'] else 'INVALID'}"
    )
    if not sig["valid"]:
        raise SystemExit("checkout signature does not match the shop's address")

    wrapper = seal(ag, src["settle"], src["chain_info"], mandate, keys)
    cid = wrapper["body"]["contract_id"]
    rec.append("T1.2", "transaction-contract", wrapper)
    rec.append("T1.2", "state", sm.move(cid, "created"))
    print(f"(2) contract {cid} hash {wrapper['hash'][:16]}...")

    routing = route_payment(wrapper, mandate, 0, kst(src["order"]["ts"]))
    rec.append("T1.3", "routing", routing)
    print(f"(3) routing: {routing['decision']} {routing['reasons']}")
    if routing["decision"] == "reject":
        rec.append("T1.3", "state", sm.move(cid, "cancelled"))
        rec.write()
        raise SystemExit("rejected by the mandate")
    if routing["decision"] == "confirm":
        prompt = f"{wrapper['body']['parties']['seller']}에게 {routing['amount']:,} credits 결제를 승인합니까? 사유: {', '.join(routing['reasons'])}"
        confirm = ask_human(prompt, args.yes)
        rec.append("T1.3", "human-confirm", confirm)
        print(f"    confirm: {confirm['answer']} via {confirm['channel']}")
        if confirm["answer"] != "y":
            rec.append("T1.3", "state", sm.move(cid, "cancelled"))
            rec.write()
            raise SystemExit("not confirmed")
    rec.append("T1.3", "state", sm.move(cid, "pending"))

    settle = src["settle"]
    evidence = {
        "ledger_seq": settle["seq"],
        "ledger_event_hash": settle["hash"],
        "order_seq": src["order"]["seq"],
        "order": settle["data"]["order"],
        "checkout_hash": settle["data"]["checkout_hash"],
        "tx_hash": settle["data"]["tx_hash"],
        "fee_tx_hash": settle["data"]["fee_tx_hash"],
        "tx_block": src["chain_txs"]["tx_hash"]["receipt"]["blockNumber"],
        "fee_tx_block": src["chain_txs"]["fee_tx_hash"]["receipt"]["blockNumber"],
        "explorer": settle["data"]["tx_url"],
    }
    ids, _, event = settle_and_receipt(
        ledger, sm, wrapper, keys["platform"], kst(settle["ts"]), evidence
    )
    lp = ledger_payload(ledger, cid, [e for e in ledger.entries if e["id"] in ids])
    lp["outside_the_three_accounts"] = (
        f"the buyer's gas, standard {event['fee_breakdown']['network_fee_half'] * 2} credits, paid to the network, not to the market"
    )
    rec.append("T1.4", "ledger", lp)
    print(
        f"(4) entries {lp['contract_account_totals']} sum {lp['contract_account_totals_sum']}"
    )
    rec.append("T1.5", "transaction-event", event)
    print(
        f"(5) event settled tag {event['platform_auth_tag'][:16]}..., ledger seq {evidence['ledger_seq']}, tx {evidence['tx_hash'][:18]}..."
    )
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

    # ---- mock refund of the real trade, chained onto e2e.jsonl ----
    p = wrapper["body"]["parties"]
    first_id = min(event["ledger_entry_ids"])
    before = {
        a: sum(
            e["delta"] for e in ledger.entries if e["acct"] == a and e["id"] < first_id
        )
        for a in (p["buyer"], p["seller"])
    }
    rr = Recorder(ROOT / "logs" / "refund.jsonl", prev_hash=rec.prev, start_seq=rec.seq)
    requested = settle["ts"] + REFUND_DELAY_S
    rr.append(
        "R1",
        "refund-request",
        {
            "mock": True,
            "contract_id": cid,
            "contract_hash": wrapper["hash"],
            "settled_event_hash": digest(event),
            "requested_by": p["buyer"],
            "reason": REFUND_REASON,
            "requested_at": kst(requested),
            "within_warranty": requested
            <= settle["ts"] + wrapper["body"]["terms"]["warranty_hours"] * 3600,
            "balances_before_original_trade": before,
        },
    )
    n_before = len(ledger.entries)
    ids, _, revent = refund(
        ledger, sm, wrapper, event, keys["platform"], REFUND_REASON, kst(requested + 60)
    )
    lp = ledger_payload(ledger, cid, [e for e in ledger.entries if e["id"] in ids])
    lp["entries_before_refund"] = n_before
    rr.append("R2", "ledger", lp)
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
        f"refund (mock): entries {n_before} -> {len(ledger.entries)}, new sum {lp['new_entries_sum']}, ledger total {ledger.total()}"
    )
    print(line)
    print(f"second refund attempt: {second}")
    print(
        f"wrote {rr.path.relative_to(ROOT)} ({len(rr.lines)} records, last hash {rr.prev[:16]}...)"
    )


if __name__ == "__main__":
    main()
