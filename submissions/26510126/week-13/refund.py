"""정산된 거래 하나를 환불한다. 원 결제 줄은 지우지 않고 반대 항목을 같은 txn_id로 append한다.

    python refund.py --txn ct-o-b938d0e1af9b --reason "..."
"""
import argparse, os, time

from mock_payment import Ledger, auth_tag
from record import Record, ledger_entries, balances

HERE = os.path.dirname(os.path.abspath(__file__))


def refund(args):
    rec = Record(args.log)
    txn = args.txn
    contract = rec.contract(txn)
    if contract is None:
        raise SystemExit(f"no contract {txn}")
    state = rec.state(txn)
    if state != "settled":
        raise SystemExit(f"{txn} is {state}; only a settled trade can be refunded here")

    settled = rec.of("event", txn)[-1]["data"]
    amount, fee = settled["amount"], settled["fee"]

    # 이 거래가 처음 원장에 닿기 직전의 잔고(= 원 거래 전 잔고)
    first_post = rec.of("ledger_post", txn)[0]["seq"]
    before_entries = []
    for l in rec.lines:
        if l["kind"] == "ledger_post" and l["seq"] < first_post:
            before_entries.extend(l["data"]["entries"])
    before_trade = balances(before_entries)

    ledger = Ledger()
    ledger.entries = ledger_entries(rec)
    n0 = len(ledger.entries)
    # 원 결제 {"user": -amount, "seller": amount-fee, "platform": fee}의 반대 항목
    ledger.post(txn, {"user": +amount, "seller": -(amount - fee), "platform": -fee})
    new = ledger.entries[n0:]
    rec.append("ledger_post", txn, {"entries": new, "sum": sum(e["delta"] for e in new),
                                    "reverses": "settled", "reason": args.reason})

    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": txn,
        "contract_hash": contract["hash"],
        "amount": amount,
        "fee": fee,
        "refunds_event_tag": settled["platform_auth_tag"],
        "reason": args.reason,
        "refunded_at": time.time(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    rec.append("event", txn, event)
    rec.transition(txn, "refunded", args.reason)

    after = balances(ledger.entries)
    ok = after["user"] == before_trade["user"] and after["seller"] == before_trade["seller"]
    rec.append("balance_check", txn, {"balances": after, "sum": sum(after.values()),
                                      "ok": sum(after.values()) == 0,
                                      "before_trade": before_trade, "back_to_before_trade": ok})
    line = (f"[check] seller {before_trade['seller']} -> {after['seller']}, "
            f"user {before_trade['user']} -> {after['user']}, "
            f"platform {before_trade['platform']} -> {after['platform']}, "
            f"sum {sum(after.values())} -> {'OK' if ok and sum(after.values()) == 0 else 'FAIL'}")
    print(line)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--txn", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--log", default=os.path.join(HERE, "logs", "transaction_log.jsonl"))
    refund(p.parse_args())
