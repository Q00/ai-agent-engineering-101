#!/usr/bin/env python3
"""week-13 검증기: 거래 기록(jsonl)과 mandate.json만 읽고 거래를 다시 확인한다.

deal.py와 mock_payment.py를 import하지 않는다. 해시·태그·수수료·라우팅·장부를 여기서 따로 다시 계산한다.
공개된 데모 키와 수수료율은 contract_schema.json과 mock_payment.py에 적힌 값을 그대로 옮겨 적었다.

Usage: python verify.py [logs/transactions.jsonl] [--mandate mandate.json]
"""
import argparse
import hashlib
import hmac
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLATFORM_SECRET = b"meshkit-demo-key"
PARTY_KEYS = {"buyer": b"w13-demo-buyer-key", "seller": b"w13-demo-seller-key"}
FEE_RATE = 0.03
ACCOUNTS = ("user", "seller", "platform")
# 거래 하나가 거칠 수 있는 상태 전이
NEXT = {
    None: {"agreed", "no_deal"},
    "agreed": {"contracted"},
    "contracted": {"approved", "awaiting_human", "rejected"},
    "awaiting_human": {"approved", "declined"},
    "approved": {"settled"},
    "settled": {"settled", "refunded"},          # settlement 다음 settled 이벤트
    "refunded": {"refunded"},                    # refund 다음 refunded 이벤트·검산
}


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def tag(key, x):
    return hmac.new(key, canonical(x), hashlib.sha256).hexdigest()


class Report:
    def __init__(self):
        self.fails = 0

    def check(self, ok, what):
        print(f"  {'PASS' if ok else 'FAIL'}  {what}")
        self.fails += 0 if ok else 1
        return ok


def route(mandate, amount, seller):
    if seller in mandate["blocked"]:
        return "reject"
    if amount <= mandate["auto_limit"] and seller in mandate["trusted"]:
        return "auto"
    return "confirm"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", default=str(HERE / "logs" / "transactions.jsonl"))
    ap.add_argument("--mandate", default=str(HERE / "mandate.json"))
    args = ap.parse_args()
    mandate = json.loads(Path(args.mandate).read_text(encoding="utf-8"))
    recs = [json.loads(l) for l in Path(args.log).read_text(encoding="utf-8").splitlines() if l.strip()]
    r = Report()

    print(f"== 기록 사슬 ({len(recs)}줄)")
    prev, broken = "0" * 64, []
    for i, x in enumerate(recs):
        body = {k: v for k, v in x.items() if k != "hash"}
        if x["seq"] != i or x["prev"] != prev or digest(body) != x["hash"]:
            broken.append(i)
        prev = x["hash"]
    r.check(not broken, "seq가 0부터 이어지고, 줄마다 앞 줄 해시를 품고, 자기 해시가 맞다"
            + (f" (깨진 줄: {broken[:5]})" if broken else ""))

    # 장부는 run마다 새로 시작하므로 run별로 다시 쌓는다
    ledgers, state, signed, settled_ev, before_bal, contract_of = {}, {}, {}, {}, {}, {}

    def bal(run):
        return {a: sum(e["delta"] for e in ledgers[run] if e["acct"] == a) for a in ACCOUNTS}

    for x in recs:
        txn, kind, d, run = x["txn"], x["kind"], x["data"], x["run"]
        ledgers.setdefault(run, [])
        print(f"== #{x['seq']} {txn} {kind} → {x['state']}")
        r.check(x["state"] in NEXT.get(state.get(txn), set()),
                f"상태 전이 {state.get(txn)} → {x['state']} 가 허용된다")
        state[txn] = x["state"]

        if kind == "negotiation" and x["state"] == "agreed":
            last = d["turns"][-1]
            r.check(last.get("accept") is True and last["unit_price"] == d["unit_price"],
                    f"마지막 발언이 {d['unit_price']:,}원 수락이다")
            r.check(d["total"] == d["unit_price"] * d["qty"], f"합계 {d['total']:,} = 단가 × 수량")
            contract_of[txn] = {"agreement_hash": digest(d), "agreement": d}

        elif kind == "contract":
            b = d["body"]
            signed[txn] = d
            r.check(b["schema"] == "meshkit.transaction-contract/v1" and b["contract_id"] == txn, "스키마와 계약 ID")
            r.check(digest(b) == d["hash"], "계약 해시 = sha256(canonical(body))")
            r.check(all(hmac.compare_digest(tag(PARTY_KEYS[k], b), d["auth_tags"][k]) for k in PARTY_KEYS),
                    "buyer·seller 인증 태그를 다시 계산하면 같다")
            a = contract_of[txn]
            r.check(b["negotiation_ref"] == a["agreement_hash"], "계약이 바로 앞 합의문의 해시를 가리킨다")
            r.check(b["offer"]["total"] == a["agreement"]["total"]
                    and b["parties"]["seller"] == a["agreement"]["seller"], "계약 금액·판매자가 합의문과 같다")

        elif kind == "route":
            b = signed[txn]["body"]
            r.check(d["mandate_hash"] == digest(mandate), "기록된 mandate 해시가 지금 mandate.json과 같다")
            want = route(mandate, b["offer"]["total"], b["parties"]["seller"])
            r.check(d["decision"] == want, f"라우팅 {d['decision']} = mandate로 다시 판정한 {want}")

        elif kind == "human_confirm":
            r.check(d["approved"] == (d["answer"] == "y"), f"사람 응답 '{d['answer']}'과 승인 여부가 일치")

        elif kind == "settlement":
            b = signed[txn]["body"]
            amount = b["offer"]["total"]
            fee = round(amount * FEE_RATE)
            before_bal[txn] = bal(run)
            r.check(d["balances_before"] == before_bal[txn], "정산 전 잔고가 앞선 기록으로 쌓은 장부와 같다")
            moves = {e["acct"]: e["delta"] for e in d["entries"]}
            r.check(moves == {"user": -amount, "seller": amount - fee, "platform": fee},
                    f"항목 user {-amount:,} / seller {amount - fee:,} / platform {fee:,} (수수료 3%)")
            r.check(all(e["txn"] == txn for e in d["entries"]) and sum(moves.values()) == 0, "세 항목 합 0")
            ledgers[run] += d["entries"]
            now = bal(run)
            r.check(now == d["balances_after"] and sum(now.values()) == 0 == d["ledger_sum"],
                    f"다시 쌓은 장부 잔고 {now}, 전체 합 0")

        elif kind == "event":
            ev = d["event"]
            rest = {k: v for k, v in ev.items() if k != "platform_auth_tag"}
            r.check(ev["schema"] == "meshkit.transaction-event/v1" and ev["event"] == x["state"],
                    f"{ev['event']} 이벤트 스키마")
            r.check(ev["contract_id"] == txn and ev["contract_hash"] == signed[txn]["hash"],
                    "이벤트가 계약 ID와 계약 해시를 참조한다")
            r.check(hmac.compare_digest(tag(PLATFORM_SECRET, rest), ev["platform_auth_tag"]),
                    "플랫폼 인증 태그를 다시 계산하면 같다")
            if ev["event"] == "settled":
                settled_ev[txn] = ev
            else:
                r.check(ev["refund_of"] == settled_ev[txn]["platform_auth_tag"]
                        and ev["amount"] == settled_ev[txn]["amount"] and ev["fee"] == settled_ev[txn]["fee"],
                        "환불 이벤트가 원 settled 이벤트를 가리키고 금액·수수료가 같다")

        elif kind == "refund":
            ev = settled_ev[txn]
            amount, fee = ev["amount"], ev["fee"]
            moves = {e["acct"]: e["delta"] for e in d["entries"]}
            r.check(moves == {"user": amount, "seller": -(amount - fee), "platform": -fee},
                    "환불 항목이 원 정산 항목의 정확한 반대다")
            n_before = len(ledgers[run])
            ledgers[run] += d["entries"]
            orig = [e for e in ledgers[run] if e["txn"] == txn]
            r.check(len(orig) == 6 and d["entries_total"] == n_before + 3,
                    f"원 항목 3개가 남아 있고 3개가 덧붙었다 (장부 {n_before} → {n_before + 3})")
            now = bal(run)
            r.check(now == d["balances_after"] and sum(now.values()) == 0, f"환불 뒤 장부 {now}, 합 0")

        elif kind == "check":
            now, was = bal(run), before_bal[txn]
            same = now["seller"] == was["seller"] and now["user"] == was["user"]
            print(f"        기록된 검산: {d['line']}")
            r.check(same and d["ok"], f"다시 계산: seller {now['seller']:,} == {was['seller']:,}, "
                                      f"user {now['user']:,} == {was['user']:,} (거래 전)")

    for txn, s in state.items():
        r.check(s in {"refunded", "settled", "rejected", "declined", "no_deal"}, f"{txn}는 끝난 상태({s})에서 멈췄다")

    print(f"\n{'OK' if r.fails == 0 else 'FAILED'}: 실패 {r.fails}건")
    return 0 if r.fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
