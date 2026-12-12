"""결제된(paid) 또는 정산된(settled) 거래 하나를 환불한다.
원 결제 줄은 지우지 않고, 원 결제 항목의 반대 항목을 같은 txn_id로 append한다.

    python refund.py --trade T3-kimchi --reason "..."

환불은 두 갈래다. 가게 몫(seller -> user)은 가게가 실제로 보낸 체인 송금이 증거이고,
시장 수수료 몫(platform -> user)은 Round 4 시장이 수수료를 돌려주지 않으므로 모의 항목이다.
두 갈래를 다 적어야 장부 합이 0이고 손님 잔고가 거래 전으로 돌아온다.
"""
import argparse, os, time

from mock_payment import Ledger, auth_tag
from record import Record, ledger_entries, balances
from trade import load_sale, terms

HERE = os.path.dirname(os.path.abspath(__file__))


def refund(args):
    rec = Record(args.log)
    sale = load_sale(args.trade)
    txn = "ct-" + terms(sale)["order"]
    contract = rec.contract(txn)
    if contract is None:
        raise SystemExit(f"no contract {txn}")
    state = rec.state(txn)
    if state not in ("paid", "settled"):
        raise SystemExit(f"{txn} is {state}; only a paid or settled trade can be refunded")

    posts = rec.of("ledger_post", txn)
    original = {e["acct"]: e["delta"] for e in posts[0]["data"]["entries"]}
    first_event = rec.of("event", txn)[0]["data"]

    # 이 거래가 처음 원장에 닿기 직전의 잔고(= 원 거래 전 잔고)
    before_entries = []
    for l in rec.lines:
        if l["kind"] == "ledger_post" and l["seq"] < posts[0]["seq"]:
            before_entries.extend(l["data"]["entries"])
    before_trade = balances(before_entries)

    # 각 갈래의 증거
    cr = sale.get("chain_refund")
    legs = []
    if original.get("seller"):
        legs.append({"from": "seller", "to": "user", "credits": original["seller"],
                     "evidence": ({"chain_tx": cr["tx"], "block": cr["block"], "status": cr["status"],
                                   "from": cr["from"], "to": cr["to"], "tool": cr["tool"]}
                                  if cr and cr["credits"] == original["seller"] else "mock")})
    if original.get("platform"):
        legs.append({"from": "platform", "to": "user", "credits": original["platform"],
                     "evidence": "mock: the Round 4 market keeps its fee; this leg is not on chain"})

    ledger = Ledger()
    ledger.entries = ledger_entries(rec)
    n0 = len(ledger.entries)
    ledger.post(txn, {a: -v for a, v in original.items()})     # 원 결제의 정확한 반대 항목
    new = ledger.entries[n0:]
    rec.append("ledger_post", txn, {"entries": new, "sum": sum(e["delta"] for e in new),
                                    "reverses": posts[0]["seq"], "legs": legs, "reason": args.reason})

    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": txn,
        "contract_hash": contract["hash"],
        "amount": -original["user"],
        "refunds_event_tag": first_event["platform_auth_tag"],
        "legs": legs,
        "reason": args.reason,
        "refunded_at": cr["ts"] if cr else time.time(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    rec.append("event", txn, event)
    rec.transition(txn, "refunded", args.reason)

    after = balances(ledger.entries)
    ok = after["user"] == before_trade["user"] and after["seller"] == before_trade["seller"]
    rec.append("balance_check", txn, {"balances": after, "sum": sum(after.values()),
                                      "ok": sum(after.values()) == 0,
                                      "before_trade": before_trade, "back_to_before_trade": ok})
    print(f"[check] seller {before_trade['seller']} -> {after['seller']}, "
          f"user {before_trade['user']} -> {after['user']}, "
          f"platform {before_trade['platform']} -> {after['platform']}, "
          f"sum {sum(after.values())} -> {'OK' if ok and sum(after.values()) == 0 else 'FAIL'}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--trade", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--log", default=os.path.join(HERE, "logs", "transaction_log.jsonl"))
    refund(p.parse_args())
