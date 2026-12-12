"""제3자 재생 검증. 거래 기록 파일 하나만 읽고, 거래가 규칙대로 진행됐는지 처음부터 다시 계산한다.

    python verify.py logs/transaction_log.jsonl

쓰는 것은 강의의 mock_payment.py(공개 코드)와 record.py의 공개 실습 키뿐이다.
trade.py와 refund.py가 출력한 값은 믿지 않고 다시 계산해 대조한다.
"""
import json, sys

from mock_payment import FEE_RATE, auth_tag, digest, route_payment
from record import GENESIS, TRANSITIONS, line_hash, party_tag

ACCTS = ("user", "seller", "platform")


class Check:
    def __init__(self):
        self.fails = 0
        self.n = 0

    def __call__(self, ok, what):
        self.n += 1
        if not ok:
            self.fails += 1
        print(f"  {'ok  ' if ok else 'FAIL'} {what}")
        return ok


def main(path):
    lines = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    c = Check()

    print("[chain] append-only hash chain")
    prev, broken = GENESIS, []
    for i, l in enumerate(lines, 1):
        if not (l["seq"] == i and l["prev"] == prev and line_hash(l) == l["hash"]):
            broken.append(i)
        prev = l["hash"]
    c(not broken, f"{len(lines)} lines, every prev/hash recomputed" + (f"; broken at {broken}" if broken else ""))

    mandates = {}
    running = {a: 0 for a in ACCTS}
    txns = []
    st = {}
    for l in lines:
        k, txn, d = l["kind"], l["txn"], l["data"]
        if k == "mandate":
            c(digest(d["mandate"]) == d["hash"], f"mandate {d['mandate']['mandate_id']} hash")
            mandates[d["hash"]] = d["mandate"]
            continue
        if txn not in st:
            st[txn] = {"agreement": None, "contract": None, "states": [None], "routing": None,
                       "human": None, "posts": [], "events": [], "before": dict(running)}
            txns.append(txn)
            print(f"\n[{txn}]")
        t = st[txn]
        if k == "negotiation_agreement":
            t["agreement"] = d["agreement"]
            a = d["agreement"]
            c(True, f"(1) agreement: {a['buyer']} accepts {a['name'][:24]}… at {a['price']} {a['currency']}")
        elif k == "contract":
            c(t["contract"] is None, "(2) contract appears once (never redefined)")
            t["contract"] = d
            b = d["body"]
            c(b["schema"] == "meshkit.transaction-contract/v1", "(2) schema meshkit.transaction-contract/v1")
            c(b["contract_id"] == txn, "(2) contract_id == txn")
            c(digest(b) == d["hash"], "(2) hash == sha256(canonical(body))")
            c(all(party_tag(r, b) == d["auth_tags"][r] for r in ("buyer", "seller")), "(2) buyer/seller HMAC tags")
            a = t["agreement"]
            c(a is not None and b["agreement_hash"] == digest(a), "(2) contract binds the agreement (agreement_hash)")
            c(a is not None and b["offer"]["total"] == a["price"] and b["parties"]["seller"] == a["seller"]
              and b["parties"]["buyer"] == a["buyer"], "(2) price and parties equal the agreement")
        elif k == "state":
            frm, to = d["from"], d["to"]
            c(frm == t["states"][-1] and to in TRANSITIONS[frm], f"state {frm} -> {to}")
            if to == "refunded":
                c(t["events"] and t["events"][-1]["event"] == "refunded", "refunded only after a refunded event")
            if to == "paid" and t["routing"] == "confirm":
                h = t["human"]
                c(h is not None and h["answer"] == "y", "paid only after a human said y")
            t["states"].append(to)
        elif k == "routing":
            m = mandates.get(d["mandate_hash"])
            c(m is not None, "(3) routing names a mandate present in the log")
            expect = route_payment(t["contract"], m) if d["reason"] != "mandate outside valid window" else "reject"
            c(d["decision"] == expect, f"(3) route recomputed = {expect} (logged {d['decision']}: {d['reason']})")
            t["routing"] = d["decision"]
        elif k == "human_confirm":
            t["human"] = d
            c(t["routing"] == "confirm", f"human confirm asked because routing said confirm; answer {d['answer']!r} by {d['by']}")
        elif k == "ledger_post":
            es = d["entries"]
            c(all(e["txn"] == txn for e in es), "(4) entries carry this txn_id")
            c(sum(e["delta"] for e in es) == 0, "(4) entries sum to 0")
            moves = {e["acct"]: e["delta"] for e in es}
            if not t["posts"]:
                if d.get("basis") == "chain":
                    s_, p_ = d["transfers"]["seller"], d["transfers"]["platform"]
                    want = {"user": -(s_["credits"] + p_["credits"]), "seller": s_["credits"], "platform": p_["credits"]}
                    c(moves == want, f"(4) payment post = the two on-chain transfers {want}")
                    c(s_["data"][2:] == t["contract"]["body"]["refs"]["checkout_hash"] == p_["data"][2:],
                      "(4) both transfers carry the contract's checkout hash in tx data")
                else:
                    amt = t["contract"]["body"]["offer"]["total"]
                    fee = round(amt * FEE_RATE)
                    want = {"user": -amt, "seller": amt - fee, "platform": fee}
                    c(moves == want, f"(4) settle post = {want}")
            else:
                c(moves == {a: -v for a, v in t["posts"][0].items()},
                  "(R) refund post is the exact reverse of the original payment post")
                legs = d.get("legs")
                legs is None or c(sorted((g["from"], g["credits"]) for g in legs)
                  == sorted((a, v) for a, v in t["posts"][0].items() if a != "user"),
                  "(R) refund legs cover every account that received money: "
                  + ", ".join(f"{g['from']} {g['credits']} ({'chain ' + g['evidence']['chain_tx'][:10] if isinstance(g['evidence'], dict) else 'mock'})" for g in legs))
            t["posts"].append(moves)
            for e in es:
                running[e["acct"]] += e["delta"]
        elif k == "balance_check":
            c(d["balances"] == running, f"(4) logged balances {d['balances']} = recomputed")
            c(sum(running.values()) == 0, "(4) three accounts sum to 0")
            if "before_trade" in d:
                c(d["before_trade"] == t["before"], f"(R) before-trade balances {t['before']} recomputed")
                c(running["seller"] == t["before"]["seller"] and running["user"] == t["before"]["user"],
                  f"(R) after refund seller {running['seller']} == {t['before']['seller']}, "
                  f"user {running['user']} == {t['before']['user']}")
        elif k == "event":
            ev = dict(d)
            tag = ev.pop("platform_auth_tag")
            c(ev["schema"] == "meshkit.transaction-event/v1", f"(5) event {ev['event']} schema transaction-event/v1")
            c(ev["contract_id"] == txn and ev["contract_hash"] == t["contract"]["hash"],
              "(5) event references contract_id and contract_hash")
            c(auth_tag(ev) == tag, "(5) platform_auth_tag verifies")
            if ev["event"] == "settled":
                c(ev["amount"] == t["contract"]["body"]["offer"]["total"], "(5) event amount == contract offer.total")
            else:
                c(ev["amount"] == -t["posts"][0]["user"], f"(5) event amount {ev['amount']} == what the user paid")
            if ev["event"] == "refunded":
                c(t["events"] and ev["refunds_event_tag"] == t["events"][0]["platform_auth_tag"],
                  "(R) refund event points at the original payment event's tag")
            t["events"].append(d)
        elif k == "attempt":
            print(f"  ..   attempt {d['outcome']} in {d['elapsed_s']}s")

    print("\n[summary]")
    for txn in txns:
        s = st[txn]["states"][1:]
        print(f"  {txn}: {' -> '.join(s)}")
    print(f"  final balances {running}, sum {sum(running.values())}")
    print(f"\n{c.n - c.fails}/{c.n} checks passed" + ("" if c.fails == 0 else f", {c.fails} FAILED"))
    return 0 if c.fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "logs/transaction_log.jsonl"))
