# 제3자 재생 검증 — 거래 기록(JSONL) 한 개만 받아서 규칙대로 진행됐는지 확인한다.
#
#   python verify.py logs/trade-auto.jsonl
#
# trade.py는 쓰지 않는다. 기록을 처음부터 읽으며 해시·태그·라우팅·장부·상태를 다시 계산한다.
# 하나라도 어긋나면 FAIL을 찍고 종료 코드 1로 끝난다.
import json
import sys

import contract
from mock_payment import FEE_RATE, auth_tag, digest, route_payment
from record import ALLOWED

ACCOUNTS = ("user", "seller", "platform")
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def event_ok(event, signed):
    body = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    return (event["schema"] == "meshkit.transaction-event/v1"
            and auth_tag(body) == event["platform_auth_tag"]
            and event["contract_id"] == signed["body"]["contract_id"]
            and event["contract_hash"] == signed["hash"]
            and event["amount"] == signed["body"]["offer"]["total"]
            and event["fee"] == round(event["amount"] * FEE_RATE))


def main(path):
    records = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    kinds = [r["kind"] for r in records]

    def of(kind):
        return [r["data"] for r in records if r["kind"] == kind]

    # 1. 기록 사슬
    chain = all(r["seq"] == i and r["prev"] == (digest(records[i - 1]) if i else None)
                for i, r in enumerate(records))
    check("기록 사슬: seq가 이어지고 각 줄의 prev가 앞 줄의 해시와 같다", chain, f"{len(records)}줄")

    # 2. 협상을 같은 입력으로 다시 돌린다
    nego = of("negotiation")[0]
    agreement = nego["agreement"]
    market = nego["inputs"].get("market")
    replayed = contract.agreement_from_market(market) if market else contract.negotiate(**nego["inputs"])
    check("협상 재생: 기록된 입력으로 다시 만들면 같은 합의문이 나온다",
          kinds[0] == "negotiation" and replayed == agreement)
    if market:
        o, s = market["order"], market["settle"]
        check("실제 시장 거래: 정산 줄의 prev가 주문 줄의 해시이고 주문 번호가 같다",
              s["prev"] == o["hash"] and s["data"]["order"] == o["data"]["order"],
              f'{s["data"]["order"]}, 시장 장부 {o["seq"]}~{s["seq"]}')
    if not agreement["agreed"]:
        check("결렬된 협상 뒤에는 아무 기록도 없다", len(records) == 1)
        return

    # 3. 계약
    signed = of("contract")[0]
    body = signed["body"]
    offer = body["offer"]
    check("계약이 협상 바로 다음에 있고 스키마가 meshkit.transaction-contract/v1 이다",
          kinds[1] == "contract" and body["schema"] == contract.SCHEMA)
    check("계약 해시가 body에서 다시 계산한 값과 같다", digest(body) == signed["hash"])
    check("계약 인증 태그 셋(user, seller, platform)이 모두 맞다",
          all(contract.party_tag(p, body) == signed["auth_tags"].get(p) for p in ACCOUNTS))
    if market:
        check("계약의 손님·가게·금액이 시장 정산 줄과 같다",
              body["parties"] == {"user": market["settle"]["data"]["buyer"], "seller": market["shop_name"]}
              and offer["total"] == market["settle"]["data"]["amount"])
    check("계약이 그 협상을 가리키고, 금액이 합의와 같다",
          body["negotiation_hash"] == digest(agreement)
          and offer["total"] == agreement["total"] == offer["unit_price"] * offer["qty"],
          f"total={offer['total']}")

    # 4. 라우팅
    routing = of("routing")[0]
    decision = routing["decision"]
    check("라우팅 판정이 기록된 mandate로 다시 계산한 값과 같다",
          route_payment(signed, routing["mandate"]) == decision, decision)
    approved = decision == "auto" or (decision == "confirm" and (routing["human"] or {}).get("answer") == "y")
    if decision == "confirm":
        check("confirm 경로에 사람의 답이 남아 있다", routing["human"] is not None,
              json.dumps(routing["human"], ensure_ascii=False))

    # 5. 상태 전이
    states = of("state")
    legal, cur = True, None
    for s in states:
        legal = legal and s["from"] == cur and s["to"] in ALLOWED[cur]
        cur = s["to"]
    check("상태 전이가 전부 허용된 전이다", legal,
          " -> ".join(s["to"] for s in states))
    check("승인되지 않은 거래는 cancelled로 끝나고, 승인된 거래는 settled 또는 refunded로 끝난다",
          cur in ({"settled", "refunded"} if approved else {"cancelled"}), cur)

    # 6. 장부 — 기록된 항목만으로 다시 더한다
    postings = of("ledger")
    entries = [e for p in postings for e in p["entries"]]
    events = of("event")
    if not approved:
        check("결제하지 않은 거래에는 장부 항목도 이벤트도 없다", not entries and not events)
        return
    amount = offer["total"]
    fee = round(amount * FEE_RATE)
    moves = [{e["acct"]: e["delta"] for e in p["entries"]} for p in postings]
    check("장부 묶음마다 항목 합이 0이다", all(sum(m.values()) == 0 for m in moves))
    check("모든 항목이 이 계약의 contract_id를 txn으로 쓴다",
          all(e["txn"] == body["contract_id"] for e in entries))
    check("정산 항목이 user -금액, seller +(금액-수수료), platform +수수료 이다",
          moves[0] == {"user": -amount, "seller": amount - fee, "platform": fee},
          json.dumps(moves[0]))

    # 기록에 적힌 잔고는 그 시점까지의 항목을 다시 더한 값과 같아야 한다
    for snap in of("balances"):
        upto = entries[:3] if snap["after"] == "settle" else entries
        calc = {a: sum(e["delta"] for e in upto if e["acct"] == a) for a in ACCOUNTS}
        check(f"기록된 잔고({snap['after']} 뒤)가 항목을 다시 더한 값과 같고 합이 0이다",
              all(snap[a] == calc[a] for a in ACCOUNTS) and snap["sum"] == 0 == sum(calc.values()),
              json.dumps({a: snap[a] for a in ACCOUNTS}))

    # 7. 이벤트
    check("정산 이벤트: 스키마·인증 태그가 맞고 계약 ID·해시·금액이 계약과 같다",
          events[0]["event"] == "settled" and event_ok(events[0], signed))

    # 8. 환불
    balance = {a: sum(e["delta"] for e in entries if e["acct"] == a) for a in ACCOUNTS}
    if cur == "refunded":
        check("환불은 원 결제의 정확한 반대 항목을 덧붙인 것이고, 원 항목은 그대로 있다",
              len(moves) == 2 and moves[1] == {a: -d for a, d in moves[0].items()}
              and len(entries) == 6)
        check("환불 이벤트: 스키마·인증 태그가 맞고 같은 계약을 가리킨다",
              len(events) == 2 and events[1]["event"] == "refunded" and event_ok(events[1], signed))
        check("환불 후 세 계정 잔고가 모두 거래 전(0)과 같다", all(v == 0 for v in balance.values()),
              json.dumps(balance))
    else:
        check("환불이 없으면 장부 묶음과 이벤트가 하나씩이다", len(moves) == 1 and len(events) == 1)
    check("세 계정 잔고의 합이 0이다", sum(balance.values()) == 0, json.dumps(balance))


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as exc:  # 기록이 깨져서 읽다가 넘어지는 것도 실패다
        check(f"기록을 끝까지 읽었다: {type(exc).__name__}: {exc}", False)
    print(f"\n{'OK' if all(results) else 'FAILED'}: {sum(results)}/{len(results)} 통과")
    sys.exit(0 if all(results) else 1)
