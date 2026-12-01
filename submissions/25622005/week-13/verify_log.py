# Replays logs/trade-3.jsonl and checks the trade against the rules, using nothing but the log
# and the public hashing/routing code in mock_payment.py.
#   python verify_log.py [path] [--head HASH]       exit code 0 = every check passed
# --head: the record_hash of the last record as published outside the log (README). The chain uses a plain hash,
# so a log rewritten or cut short as a whole is consistent in itself; only a value kept elsewhere shows it.
import hmac, json, sys
from mock_payment import FEE_RATE, auth_tag, digest, route_payment

ACCOUNTS = ("user", "seller", "platform")
results = []


def check(name: str, ok: bool, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f": {detail}" if detail else ""))


def tag_ok(event: dict) -> bool:
    body = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    return hmac.compare_digest(event.get("platform_auth_tag", ""), auth_tag(body))


def main(path: str, head=None):
    log = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    if head:
        check("last record = published head", bool(log) and log[-1]["record_hash"] == head, log[-1]["record_hash"][:16] if log else "")

    # the record chain: nothing removed, reordered or edited
    chain = True
    for i, rec in enumerate(log):
        body = {k: v for k, v in rec.items() if k != "record_hash"}
        chain &= rec["seq"] == i + 1 and digest(body) == rec["record_hash"]
        chain &= rec["prev"] == (log[i - 1]["record_hash"] if i else None)
    check("log chain (seq, prev, record_hash)", chain, f"{len(log)} records")

    steps = [r["step"] for r in log]
    check("five steps in order", steps[:5] == ["negotiation", "contract", "routing", "settlement", "event"], str(steps))
    if not all(results):
        print("the log is not intact; the remaining checks were not run -> FAIL")
        sys.exit(1)
    neg, con, rou, stl, evt = (r["data"] for r in log[:5])
    body, cid = con["body"], con["body"]["contract_id"]

    # 1-2 negotiation and contract
    check("contract schema", body["schema"] == "meshkit.transaction-contract/v1")
    check("contract hash = sha256(body)", digest(body) == con["hash"], con["hash"][:16])
    check("contract auth_tags", all(hmac.compare_digest(
        con["auth_tags"][p], auth_tag({"party": p, "contract_hash": con["hash"]})) for p in ("user", "seller")))
    check("contract binds the negotiation", body["negotiation_hash"] == digest({"turns": neg["turns"]}))
    a = neg["agreement"]
    check("contract terms = agreement", body["offer"]["total"] == a["total"]
          and body["parties"] == {"user": a["user"], "seller": a["seller"]}, f"total {a['total']}")

    # 3 routing: recompute the decision from the logged mandate
    again = route_payment(con, rou["mandate"])
    check("routing decision reproduces", again == rou["decision"] and rou["contract_hash"] == con["hash"], again)
    human_yes = bool(rou.get("human")) and rou["human"].get("answer") == "y"
    check("payment was allowed to execute", again == "auto" or (again == "confirm" and human_yes))

    # 4 settlement
    amount = body["offer"]["total"]
    fee = round(amount * FEE_RATE)
    moves = {e["acct"]: e["delta"] for e in stl["entries"]}
    check("settlement entries", moves == {"user": -amount, "seller": amount - fee, "platform": fee}
          and all(e["txn"] == cid for e in stl["entries"]), str(moves))
    ledger = list(stl["entries"])
    bal = lambda acct: stl["balances_before"][acct] + sum(e["delta"] for e in ledger if e["acct"] == acct)
    check("balances after settlement, sum 0", {x: bal(x) for x in ACCOUNTS} == stl["balances"]
          and sum(e["delta"] for e in ledger) == 0 and stl["state"] == "settled", str(stl["balances"]))

    # 5 event
    e = evt["event"]
    check("event schema and contract reference", e["schema"] == "meshkit.transaction-event/v1"
          and e["event"] == "settled" and e["contract_id"] == cid and e["contract_hash"] == con["hash"])
    check("event amounts", e["amount"] == amount and e["fee"] == fee)
    check("event platform_auth_tag", tag_ok(e), e["platform_auth_tag"][:16])

    # refund, if the log has one
    refunds = [r for r in log if r["step"] == "refund" and r["data"]["contract_id"] == cid]
    if not refunds:
        print("      (no refund in this log)")
    else:
        check("exactly one refund", len(refunds) == 1)
        rf = refunds[0]
        d = rf["data"]
        back = {x["acct"]: x["delta"] for x in d["entries"]}
        check("refund entries are the opposite, same txn", back == {k: -v for k, v in moves.items()}
              and all(x["txn"] == cid for x in d["entries"]), str(back))
        check("original payment still in the log", rf["seq"] > log[3]["seq"] and log[3]["data"]["entries"] == stl["entries"]
              and d["refunds_record_seq"] == log[3]["seq"], f"record {log[3]['seq']} kept, refund is record {rf['seq']}")
        asks = [r for r in log if r["step"] == "refund_request" and r["data"]["contract_id"] == cid]
        if asks:        # logs written before the request step existed go straight from settled to refunded
            q = asks[0]["data"]
            check("refund request cites the payment receipt", len(asks) == 1 and log[4]["seq"] < asks[0]["seq"] < rf["seq"]
                  and q["receipt_record_seq"] == log[4]["seq"] and q["receipt_auth_tag"] == e["platform_auth_tag"]
                  and q["amount"] == amount and q["requested_by"] == body["parties"]["user"],
                  f"record {asks[0]['seq']} cites receipt record {log[4]['seq']}")
            check("state settled -> refund_requested -> refunded", q["from_state"] == "settled"
                  and q["state"] == "refund_requested" and d["from_state"] == "refund_requested"
                  and d["state"] == "refunded" and d["request_record_seq"] == asks[0]["seq"])
        else:
            check("state settled -> refunded", d["from_state"] == "settled" and d["state"] == "refunded")
        ledger += d["entries"]
        now = {x: bal(x) for x in ACCOUNTS}
        check("sum of all entries still 0", sum(x["delta"] for x in ledger) == 0 and now == d["balances"], str(now))
        b = stl["balances_before"]
        check("seller and user back to before the trade", now["seller"] == b["seller"] and now["user"] == b["user"],
              f"seller {now['seller']} == {b['seller']}, user {now['user']} == {b['user']}")
        ev = [r["data"]["event"] for r in log if r["step"] == "event" and r["data"]["event"]["event"] == "refunded"]
        check("refund receipt (second event)", len(ev) == 1 and tag_ok(ev[0]) and ev[0]["contract_id"] == cid
              and ev[0]["contract_hash"] == con["hash"] and ev[0]["amount"] == amount and ev[0]["fee"] == fee
              and (not asks or ev[0]["refunds_receipt_auth_tag"] == e["platform_auth_tag"]))
        check("payment receipt still valid and in place", log[4]["data"]["event"]["event"] == "settled" and tag_ok(e))

    print(f"{sum(results)}/{len(results)} passed -> {'PASS' if all(results) else 'FAIL'}")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    args = sys.argv[1:]
    head = args.pop(args.index("--head") + 1) if "--head" in args else None
    args = [a for a in args if a != "--head"]
    main(args[0] if args else "logs/trade-3.jsonl", head)
