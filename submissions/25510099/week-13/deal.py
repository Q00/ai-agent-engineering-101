#!/usr/bin/env python3
"""week-13: 협상 → 계약 → 결제 라우팅 → 정산 → 이벤트, 그리고 환불 한 건.

결제·정산은 강의의 mock_payment.py를 고치지 않고 그대로 부른다.
한 번 실행하면 거래 세 건을 차례로 처리한다.
  1. 쌀 20kg   (한도 초과)      → confirm: 터미널에서 사람이 y/n을 입력한다
  2. 계란 30구 (한도 이하·신뢰) → auto, 정산 뒤 이 거래를 환불한다
  3. 한우 등심 (금지 판매자)    → reject, 정산하지 않는다
모든 단계는 logs/transactions.jsonl에 한 줄씩 덧붙인다. 줄마다 앞 줄의 해시를 품어서
과거 줄을 고치면 verify.py가 알아챈다. 파일은 지우거나 덮어쓰지 않는다.

Usage: python deal.py [--log logs/transactions.jsonl]
"""
import argparse
import hmac
import hashlib
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from mock_payment import Ledger, auth_tag, canonical, digest, route_payment, settle_and_receipt

HERE = Path(__file__).resolve().parent

# 계약 당사자의 데모 키. 조교가 로그만으로 태그를 다시 계산할 수 있게 일부러 공개한다.
PARTY_KEYS = {"buyer": b"w13-demo-buyer-key", "seller": b"w13-demo-seller-key"}
BUYER = "buyer:household-0417"

DEALS = [
    {"item": {"name": "새청무 쌀 20kg", "grade": "A", "qty": 1, "unit": "포대"}, "seller": "dae-yangkim",
     "list": 68000, "floor": 60000, "open": 52000, "ceiling": 64000},
    {"item": {"name": "특란 30구", "grade": "B", "qty": 2, "unit": "판"}, "seller": "dae-yangkim",
     "list": 9800, "floor": 8600, "open": 8000, "ceiling": 9400},
    {"item": {"name": "한우 등심 500g", "grade": "1++", "qty": 1, "unit": "팩"}, "seller": "grade-faker",
     "list": 46000, "floor": 41000, "open": 38000, "ceiling": 44000},
]
REFUND_DEAL = 1                    # 두 번째 거래(계란)를 환불한다
REFUND_REASON = "배송된 계란 두 판 중 한 판이 깨져 와서 손님이 전액 환불을 요청했다"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def round10(x):
    return int(round(x / 10.0)) * 10


class Recorder:
    """append-only 거래 기록. 줄마다 seq, 앞 줄 해시(prev), 자기 해시(hash)를 단다."""

    def __init__(self, path, run_id):
        self.path, self.run_id = Path(path), run_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.seq, self.prev = 0, "0" * 64
        if self.path.exists():
            lines = [l for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
            if lines:
                last = json.loads(lines[-1])
                self.seq, self.prev = last["seq"] + 1, last["hash"]

    def append(self, txn, kind, state, data):
        rec = {"seq": self.seq, "run": self.run_id, "ts": now_iso(), "txn": txn, "kind": kind,
               "state": state, "data": data, "prev": self.prev}
        rec["hash"] = digest(rec)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.seq, self.prev = self.seq + 1, rec["hash"]
        return rec


def negotiate(deal, max_rounds=8):
    """고정 규칙 흥정. 손님은 차이의 1/3씩, 가게는 1/2씩 다가간다. 차이가 호가의 3% 이내면 받아들인다."""
    qty, ask, bid = deal["item"]["qty"], deal["list"], deal["open"]
    turns = [{"turn": 1, "from": "seller", "unit_price": ask, "say": f"{deal['item']['name']} 개당 {ask:,}원입니다."}]
    for t in range(2, max_rounds * 2 + 1):
        if t % 2 == 0:                                   # 손님 차례
            if ask <= deal["ceiling"] and ask - bid <= ask * 0.03:
                turns.append({"turn": t, "from": "buyer", "unit_price": ask, "accept": True,
                              "say": f"{ask:,}원에 하겠습니다."})
                price = ask
                break
            bid = bid if t == 2 else min(deal["ceiling"], round10(bid + (ask - bid) / 3))
            turns.append({"turn": t, "from": "buyer", "unit_price": bid, "say": f"{bid:,}원이면 사겠습니다."})
        else:                                            # 가게 차례
            if bid >= deal["floor"] and ask - bid <= ask * 0.03:
                turns.append({"turn": t, "from": "seller", "unit_price": bid, "accept": True,
                              "say": f"좋습니다, {bid:,}원에 드리겠습니다."})
                price = bid
                break
            ask = max(deal["floor"], round10(ask - (ask - bid) / 2))
            turns.append({"turn": t, "from": "seller", "unit_price": ask, "say": f"{ask:,}원까지 해 드릴게요."})
    else:
        return {"agreed": False, "turns": turns}
    total = price * qty
    return {"agreed": True, "turns": turns, "buyer": BUYER, "seller": deal["seller"], "item": deal["item"],
            "unit_price": price, "qty": qty, "total": total,
            "text": f"{BUYER}와 {deal['seller']}는 {deal['item']['name']}({deal['item']['grade']}등급) "
                    f"{qty}{deal['item']['unit']}을 개당 {price:,}원, 합계 {total:,}원에 거래하기로 합의한다."}


def make_contract(contract_id, agreement):
    body = {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": contract_id,
        "parties": {"buyer": agreement["buyer"], "seller": agreement["seller"]},
        "item": agreement["item"],
        "offer": {"unit_price": agreement["unit_price"], "qty": agreement["qty"],
                  "total": agreement["total"], "currency": "KRW"},
        "terms": {"refund": "물건에 하자가 있으면 정산 뒤에도 전액 환불한다. 원 결제는 지우지 않고 반대 항목을 덧붙인다."},
        "negotiation_ref": digest(agreement),
        "created_at": now_iso(),
    }
    tags = {role: hmac.new(key, canonical(body), hashlib.sha256).hexdigest() for role, key in PARTY_KEYS.items()}
    return {"body": body, "hash": digest(body), "auth_tags": tags}


def tag_ok(event):
    rest = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    return hmac.compare_digest(auth_tag(rest), event["platform_auth_tag"])


def balances(ledger):
    return {a: ledger.balance(a) for a in ("user", "seller", "platform")}


def entries_of(ledger, txn):
    return [e for e in ledger.entries if e["txn"] == txn]


def ask_human(signed, decision_reason):
    body = signed["body"]
    print(f"\n  [사람 확인] {body['parties']['seller']}에게 {body['offer']['total']:,}원을 결제하려 합니다. ({decision_reason})")
    t0 = time.time()
    try:
        answer = input("  결제를 승인할까요? (y/n): ").strip().lower()
    except EOFError:
        answer = ""
    return {"asked": decision_reason, "answer": answer or "(입력 없음)", "approved": answer == "y",
            "seconds": round(time.time() - t0, 1), "by": "터미널 입력"}


def refund(ledger, signed, receipt):
    """원 결제의 반대 항목을 같은 txn_id로 덧붙이고 refunded 이벤트를 만든다. 아무것도 지우지 않는다."""
    amount, fee, txn = receipt["amount"], receipt["fee"], receipt["contract_id"]
    ledger.post(txn, {"user": amount, "seller": -(amount - fee), "platform": -fee})
    event = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": txn,
             "contract_hash": signed["hash"], "amount": amount, "fee": fee,
             "refund_of": receipt["platform_auth_tag"], "reason": REFUND_REASON, "refunded_at": time.time()}
    event["platform_auth_tag"] = auth_tag(event)
    return event


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(HERE / "logs" / "transactions.jsonl"))
    args = ap.parse_args()

    mandate = json.loads((HERE / "mandate.json").read_text(encoding="utf-8"))
    run_id = uuid.uuid4().hex[:8]
    rec = Recorder(args.log, run_id)
    ledger = Ledger()
    t_run = time.time()
    print(f"run {run_id}  log {args.log}  (기록 {rec.seq}줄 뒤에 덧붙임)")
    print(f"mandate: 자동 한도 {mandate['auto_limit']:,}원, 신뢰 {mandate['trusted']}, 금지 {mandate['blocked']}")

    settled = {}
    for n, deal in enumerate(DEALS):
        txn = f"w13-{run_id}-{n + 1}"
        print(f"\n=== 거래 {n + 1} {txn}: {deal['item']['name']} / {deal['seller']}")

        agreement = negotiate(deal)
        for t in agreement["turns"]:
            print(f"  {t['from']:>6}: {t['say']}")
        if not agreement["agreed"]:
            rec.append(txn, "negotiation", "no_deal", agreement)
            print("  합의하지 못함")
            continue
        rec.append(txn, "negotiation", "agreed", agreement)

        signed = make_contract(txn, agreement)
        rec.append(txn, "contract", "contracted", signed)
        print(f"  계약 {signed['hash'][:16]}…  합계 {signed['body']['offer']['total']:,}원")

        decision = route_payment(signed, mandate)
        route = {"decision": decision, "amount": signed["body"]["offer"]["total"],
                 "seller": signed["body"]["parties"]["seller"], "mandate_id": mandate["mandate_id"],
                 "mandate_hash": digest(mandate)}
        rec.append(txn, "route", {"auto": "approved", "confirm": "awaiting_human", "reject": "rejected"}[decision], route)
        print(f"  라우팅: {decision}")

        if decision == "reject":
            print("  금지 판매자라 결제하지 않음")
            continue
        if decision == "confirm":
            reason = (f"금액 {route['amount']:,}원이 자동 한도 {mandate['auto_limit']:,}원을 넘음"
                      if route["amount"] > mandate["auto_limit"] else "신뢰 목록에 없는 판매자")
            human = ask_human(signed, reason)
            rec.append(txn, "human_confirm", "approved" if human["approved"] else "declined", human)
            print(f"  사람 응답: {human['answer']} → {'승인' if human['approved'] else '거절'}")
            if not human["approved"]:
                continue

        before = balances(ledger)
        receipt = settle_and_receipt(ledger, signed)
        after = balances(ledger)
        total = sum(after.values())
        assert total == 0, "장부 합이 0이 아님"
        assert receipt["contract_id"] == txn and receipt["contract_hash"] == signed["hash"]
        rec.append(txn, "settlement", "settled", {"entries": entries_of(ledger, txn), "balances_before": before,
                                                   "balances_after": after, "ledger_sum": total})
        ok = tag_ok(receipt)
        rec.append(txn, "event", "settled", {"event": receipt, "platform_auth_tag_ok": ok})
        print(f"  정산: user {after['user']:,} / seller {after['seller']:,} / platform {after['platform']:,}  합 {total}")
        print(f"  이벤트: settled, 계약 해시 참조 {receipt['contract_hash'][:16]}…, 플랫폼 태그 {'OK' if ok else 'FAIL'}")
        settled[n] = (signed, receipt, before)

    if REFUND_DEAL in settled:
        signed, receipt, before = settled[REFUND_DEAL]
        txn = receipt["contract_id"]
        print(f"\n=== 환불 {txn}: {REFUND_REASON}")
        n_before = len(ledger.entries)
        event = refund(ledger, signed, receipt)
        after = balances(ledger)
        total = sum(after.values())
        assert total == 0 and len(ledger.entries) == n_before + 3
        rec.append(txn, "refund", "refunded", {"entries": entries_of(ledger, txn)[-3:], "balances_after": after,
                                                "ledger_sum": total, "entries_total": len(ledger.entries)})
        ok = tag_ok(event)
        rec.append(txn, "event", "refunded", {"event": event, "platform_auth_tag_ok": ok})
        same = after["seller"] == before["seller"] and after["user"] == before["user"]
        line = (f"검산: seller {after['seller']:,} == {before['seller']:,} (거래 전), "
                f"user {after['user']:,} == {before['user']:,} (거래 전) -> {'OK' if same else 'FAIL'}")
        rec.append(txn, "check", "refunded", {"line": line, "ok": same})
        print(f"  반대 항목 3개 추가 (장부 {n_before} → {len(ledger.entries)}줄), 합 {total}, 태그 {'OK' if ok else 'FAIL'}")
        print("  " + line)

    print(f"\n끝: {time.time() - t_run:.1f}초, 기록 {rec.seq}줄")


if __name__ == "__main__":
    sys.exit(main())
