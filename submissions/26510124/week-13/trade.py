# 거래 한 건을 끝까지 닫는다: 협상 -> 계약 -> 라우팅 -> 결제·정산 -> 기록. 그리고 환불.
#
#   python trade.py run --qty 2 --out logs/trade-auto.jsonl
#   python trade.py run --qty 5 --out logs/trade-confirm.jsonl      (한도 초과 -> 사람에게 y/n)
#   python trade.py refund logs/trade-auto.jsonl
import argparse
import json
import sys
import time

import contract
from mock_payment import Ledger, auth_tag, route_payment, settle_and_receipt
from record import TradeLog, check_transition

ACCOUNTS = ("user", "seller", "platform")


def show(title, obj):
    print(f"\n== {title}")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def show_balances(ledger):
    b = {a: ledger.balance(a) for a in ACCOUNTS}
    print(f"\n잔고  user={b['user']}  seller={b['seller']}  platform={b['platform']}  합={sum(b.values())}")
    return b


def ledger_from(log):
    """기록에 남은 장부 항목으로 원장을 다시 세운다. 잔고는 어디에도 저장돼 있지 않다."""
    ledger = Ledger()
    for posting in log.of_kind("ledger"):
        ledger.entries.extend(posting["entries"])
    return ledger


def check_event_tag(event):
    body = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    if auth_tag(body) != event["platform_auth_tag"]:
        raise ValueError("이벤트 인증 태그 불일치")


def run(args):
    log = TradeLog(args.out)
    if log.records:
        sys.exit(f"{args.out} 에는 이미 거래가 있다. 기록은 덮어쓰지 않는다.")
    mandate = json.load(open(args.mandate, encoding="utf-8"))

    # 1. 협상 — 실제 시장 거래를 근거로 쓰거나(--source), 규칙 협상을 돌린다
    if args.source:
        market = json.load(open(args.source, encoding="utf-8"))
        inputs = {"market": market}
        agreement = contract.agreement_from_market(market)
        args.seller = market["shop_name"]
        if mandate["user"] != market["settle"]["data"]["buyer"]:
            sys.exit("mandate의 user가 실제 거래의 손님과 다르다")
    else:
        inputs = {"item_id": args.item, "qty": args.qty,
                  "buyer_open": args.buyer_open, "buyer_max": args.buyer_max}
        agreement = contract.negotiate(**inputs)
    log.append("negotiation", {"inputs": inputs, "agreement": agreement})
    show("1. 협상", agreement)
    if not agreement["agreed"]:
        print("\n협상 결렬. 계약을 만들지 않는다.")
        return

    # 2. 정본 계약
    signed = contract.seal(agreement, mandate["user"], args.seller, time.time())
    log.append("contract", signed)
    log.move("created", "계약 봉인")
    show("2. 계약 wrapper", signed)

    # 3. 라우팅
    decision = route_payment(signed, mandate)
    human = None
    if decision == "confirm":
        total = signed["body"]["offer"]["total"]
        prompt = f"\n[확인 필요] {args.seller} 에 {total}원 결제할까요? (y/n) "
        if args.answer:
            print(prompt + args.answer + "   <- --answer 플래그로 준 답")
            human = {"answer": args.answer, "source": "flag"}
        else:
            human = {"answer": input(prompt).strip().lower(), "source": "stdin"}
    routing = {"decision": decision, "mandate": mandate, "human": human}
    log.append("routing", routing)
    show("3. 라우팅 판정", routing)

    if decision == "reject":
        log.move("cancelled", "mandate가 금지한 판매자")
        print("\n거절. 결제하지 않는다.")
        return
    if decision == "confirm" and human["answer"] != "y":
        log.move("cancelled", "사람이 승인하지 않음")
        print("\n사람이 승인하지 않았다. 결제하지 않는다.")
        return

    # 4. 결제·정산
    log.move("paid", "자율 한도 안" if decision == "auto" else "사람이 승인")
    ledger = Ledger()
    event = settle_and_receipt(ledger, signed)
    check_event_tag(event)
    log.append("ledger", {"txn": event["contract_id"], "why": "settle", "entries": ledger.entries})
    show("4. 장부 항목", ledger.entries)
    b = show_balances(ledger)
    log.append("balances", {"after": "settle", **b, "sum": sum(b.values())})
    log.append("event", event)
    log.move("settled", "정산 이벤트 기록")
    show("5. 정산 이벤트", event)
    print(f"\n거래 기록: {args.out}  (최종 상태: {log.state})")


def refund(args):
    log = TradeLog(args.log)
    check_transition(log.state, "refunded")  # 장부를 건드리기 전에 먼저 막는다
    signed = log.of_kind("contract")[0]
    settled = [e for e in log.of_kind("event") if e["event"] == "settled"][0]
    txn, amount, fee = settled["contract_id"], settled["amount"], settled["fee"]

    ledger = ledger_from(log)
    # 이 거래가 있기 전의 잔고 = 이 거래의 항목을 뺀 합
    before = {a: sum(e["delta"] for e in ledger.entries if e["acct"] == a and e["txn"] != txn)
              for a in ACCOUNTS}
    print("환불 전")
    show_balances(ledger)

    # 원 결제를 지우지 않는다. 같은 txn으로 반대 항목을 덧붙인다.
    n = len(ledger.entries)
    ledger.post(txn, {"user": amount, "seller": -(amount - fee), "platform": -fee})
    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": txn,
        "contract_hash": signed["hash"],
        "amount": amount,
        "fee": fee,
        "refunded_at": time.time(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    log.append("ledger", {"txn": txn, "why": "refund", "entries": ledger.entries[n:]})
    show("환불로 덧붙인 장부 항목", ledger.entries[n:])
    show("환불 이벤트", event)
    print("\n환불 후")
    after = show_balances(ledger)
    ok = after["user"] == before["user"] and after["seller"] == before["seller"]
    log.append("balances", {"after": "refund", **after, "sum": sum(after.values()),
                            "before_trade": before, "matches_before_trade": ok})
    log.append("event", event)
    log.move("refunded", args.reason)
    print(f"검산: 환불 후 user {after['user']} == 거래 전 {before['user']}, "
          f"seller {after['seller']} == 거래 전 {before['seller']}, "
          f"장부 항목 {len(ledger.entries)}개(원 결제 {n}개 그대로) -> {'일치' if ok else '불일치'}")
    print(f"최종 상태: {log.state}")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--item", default="egg-20")
    r.add_argument("--qty", type=int, default=2)
    r.add_argument("--buyer-open", type=int, default=6500)
    r.add_argument("--buyer-max", type=int, default=7400)
    r.add_argument("--seller", default="salimchaeum")
    r.add_argument("--mandate", default="mandate.json")
    r.add_argument("--source", help="실제 시장 거래(주문·정산 줄) JSON. 주면 규칙 협상 대신 이것을 쓴다")
    r.add_argument("--answer", choices=["y", "n"], help="confirm 경로에서 사람 답을 미리 준다")
    r.add_argument("--out", required=True)
    r.set_defaults(fn=run)
    f = sub.add_parser("refund")
    f.add_argument("log")
    f.add_argument("--reason", default="손님 요청 환불")
    f.set_defaults(fn=refund)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
