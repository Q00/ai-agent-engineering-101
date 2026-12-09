"""거래 기록만 읽어 재생하고 규칙을 검사한다 (제3자용).

  python verify.py logs/trade-record.jsonl [--head <마지막 줄 hash>]

run_trade.py의 실행 상태는 쓰지 않는다. 기록 파일과 공개된 규칙
(mock_payment.py의 canonical·digest·auth_tag·route_payment·FEE_RATE,
contract.py의 데모 키, negotiate.py의 흥정 규칙)만으로 다시 계산해 대조한다.
하나라도 FAIL이면 종료 코드 1.
"""
import argparse
import json
import os
import sys
from datetime import datetime

import contract
import negotiate
import settlement
from mock_payment import auth_tag, digest, FEE_RATE
from record import GENESIS, line_hash

HERE = os.path.dirname(os.path.abspath(__file__))


class Checker:
    def __init__(self):
        self.fails = 0
        self.passes = 0

    def __call__(self, ok: bool, what: str) -> bool:
        print(f"{'PASS' if ok else 'FAIL'}  {what}")
        if ok:
            self.passes += 1
        else:
            self.fails += 1
        return ok


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("record")
    p.add_argument("--head", help="기대하는 마지막 줄의 hash (README에 적힌 값)")
    a = p.parse_args(argv)
    ck = Checker()
    with open(a.record, encoding="utf-8") as f:
        lines = [json.loads(x) for x in f if x.strip()]
    print(f"== verify {a.record}: {len(lines)} lines")

    # 1. 해시 체인
    prev, chain_ok = GENESIS, True
    for i, ln in enumerate(lines, 1):
        if ln["seq"] != i or ln["prev"] != prev or line_hash(ln) != ln["hash"]:
            chain_ok = ck(False, f"chain broken at line {i} (seq/prev/hash)")
        prev = ln["hash"]
    ck(chain_ok, f"hash chain over {len(lines)} lines, head {prev}")
    if a.head:
        ck(prev == a.head, f"head equals --head {a.head}")

    # 2. 줄을 순서대로 재생
    entries = []                      # 장부 재구성
    states = {}                       # contract_id -> 상태
    contracts, settled_ev, settle_posts, routings, confirms = {}, {}, {}, {}, {}
    last_neg = None
    mandate_file = digest(json.load(open(os.path.join(HERE, "mandate.json"), encoding="utf-8")))

    def bal(acct):
        return sum(e["delta"] for e in entries if e["acct"] == acct)

    for ln in lines:
        k, d, s = ln["kind"], ln["data"], ln["seq"]
        if k == "negotiation":
            re = negotiate.replay(d["inputs"])
            ck(re["rounds"] == d["rounds"] and re["deal"] == d["deal"]
               and re["unit_price"] == d["unit_price"],
               f"[{s}] negotiation {d['scenario']}: rounds replay to the same result "
               f"({d['closed_by']}, unit {d['unit_price']})")
            if d["deal"]:
                ag = d["agreement"]
                ck(ag["total"] == ag["qty"] * d["unit_price"] and digest(ag) == d["agreement_hash"],
                   f"[{s}] agreement total {ag['total']} = qty x unit, agreement_hash matches")
            last_neg = d
        elif k == "contract":
            body = d["body"]
            cid = body["contract_id"]
            probs = contract.check(d)
            ck(not probs, f"[{s}] contract {cid}: schema, hash, buyer/seller auth tags "
               + ("ok" if not probs else str(probs)))
            ag = last_neg["agreement"]
            ck(body["agreement_hash"] == last_neg["agreement_hash"]
               and body["offer"]["total"] == ag["total"]
               and body["parties"]["seller"] == ag["seller"]
               and body["offer"]["item"] == ag["item"],
               f"[{s}] contract terms equal the negotiated agreement")
            contracts[cid] = d
        elif k == "state":
            cid = d["contract_id"]
            try:
                settlement.transition(states.get(cid), d["to"])
                ok = d["from"] == states.get(cid)
            except settlement.IllegalTransition:
                ok = False
            ck(ok, f"[{s}] state {cid}: {d['from']} -> {d['to']} is a legal transition")
            if d["to"] == "paid":
                r = routings.get(cid)
                ok = r is not None and (r["decision"] == "auto" or
                                        (r["decision"] == "confirm" and confirms.get(cid) == "y"))
                ck(ok, f"[{s}] paid only after routing auto, or confirm + human y")
            if d["to"] == "settled":
                ck(cid in settled_ev and cid in settle_posts,
                   f"[{s}] settled only after a settle ledger post and a settled event")
            states[cid] = d["to"]
        elif k == "routing":
            cid = d["contract_id"]
            c = contracts[cid]
            redo = settlement.route(c, d["mandate"], datetime.fromisoformat(d["evaluated_at"]))
            ck(redo["decision"] == d["decision"] and d["contract_hash"] == c["hash"]
               and digest(d["mandate"]) == d["mandate_hash"],
               f"[{s}] routing {cid}: recomputed decision {redo['decision']} == recorded "
               f"{d['decision']} (amount {c['body']['offer']['total']}, "
               f"auto_limit {d['mandate']['auto_limit']})")
            ck(d["mandate_hash"] == mandate_file,
               f"[{s}] mandate in the record equals the published mandate.json")
            routings[cid] = d
        elif k == "human_confirm":
            ck(routings.get(d["contract_id"], {}).get("decision") == "confirm",
               f"[{s}] human answer {d['answer']!r} recorded only for a confirm routing")
            confirms[d["contract_id"]] = d["answer"]
        elif k == "ledger_post":
            cid = d["contract_id"]
            amt = contracts[cid]["body"]["offer"]["total"]
            fee = round(amt * FEE_RATE)
            before = {acct: bal(acct) for acct in ("user", "seller", "platform")}
            moves = {}
            for e in d["entries"]:
                moves[e["acct"]] = moves.get(e["acct"], 0) + e["delta"]
            want = settlement.settle_moves(amt) if d["kind"] == "settle" else settlement.refund_moves(amt)
            ck(all(e["txn"] == cid for e in d["entries"]) and moves == want == d["moves"],
               f"[{s}] {d['kind']} post {cid}: moves {moves} == rule for amount {amt}, fee {fee}")
            ck(sum(moves.values()) == 0, f"[{s}] this post sums to 0")
            if d["kind"] == "settle":
                ck(states.get(cid) == "paid", f"[{s}] settle post happens in state paid")
                settle_posts[cid] = {"before": before, "moves": moves}
            else:
                ck(states.get(cid) == "settled" and cid in settle_posts,
                   f"[{s}] refund post happens in state settled, after a settle post")
                ck(moves == {a2: -v for a2, v in settle_posts[cid]["moves"].items()},
                   f"[{s}] refund moves are the exact opposite of the settle moves")
            n_before = len(entries)
            entries.extend(d["entries"])
            after = {acct: bal(acct) for acct in ("user", "seller", "platform")}
            ck(d["balances_before"] == before and d["balances_after"] == after
               and d["sum_all_entries"] == sum(e["delta"] for e in entries) == 0,
               f"[{s}] recorded balances match replay {after}, sum of all {len(entries)} entries 0")
            ck(len(entries) == n_before + 3, f"[{s}] entries only grow ({n_before} -> {len(entries)})")
        elif k == "event":
            cid = d["contract_id"]
            c = contracts[cid]
            tag_ok = d["platform_auth_tag"] == auth_tag(
                {x: y for x, y in d.items() if x != "platform_auth_tag"})
            ck(d["schema"] == "meshkit.transaction-event/v1" and d["contract_hash"] == c["hash"]
               and d["amount"] == c["body"]["offer"]["total"]
               and d["fee"] == round(d["amount"] * FEE_RATE) and tag_ok,
               f"[{s}] {d['event']} event {cid}: schema, contract id+hash, amount, fee, "
               f"platform_auth_tag")
            if d["event"] == "settled":
                settled_ev[cid] = d
            else:
                ck(d.get("refund_of") == digest(settled_ev[cid]),
                   f"[{s}] refunded event points at the settled event (refund_of)")
        elif k == "check":
            cid = d["contract_id"]
            pre = settle_posts[cid]["before"]
            u, sl = bal("user"), bal("seller")
            ck(d["user_before_trade"] == pre["user"] == u == d["user_after_refund"]
               and d["seller_before_trade"] == pre["seller"] == sl == d["seller_after_refund"]
               and d["match"] is True,
               f"[{s}] check {cid}: user {pre['user']} -> {u}, seller {pre['seller']} -> {sl} "
               f"(balances after refund equal before trade)")
        elif k == "refused":
            ck(d["action"] == "refund" and states.get(d["contract_id"]) == "refunded",
               f"[{s}] refused second refund of {d['contract_id']} (state already refunded)")
        else:
            ck(False, f"[{s}] unknown kind {k}")

    total = sum(e["delta"] for e in entries)
    ck(total == 0, f"final: sum of all {len(entries)} ledger entries = {total}")
    print(f"final states: {states}")
    print(f"== {ck.passes} PASS, {ck.fails} FAIL")
    return 1 if ck.fails else 0


if __name__ == "__main__":
    sys.exit(main())
