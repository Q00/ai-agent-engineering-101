"""13주차 과제 실행기: 깨끗한 모의 원장에서 협상→계약→라우팅→정산→이벤트, 그리고 같은 거래의 전액 환불.

사용: python3 run_transaction.py <출력 폴더>
출력: <폴더>/transaction.jsonl (제출물 1), <폴더>/refund.jsonl (제출물 2)
LLM 호출 없음. 표준 라이브러리만 사용. 시각은 고정 시계라 몇 번 돌려도 같은 바이트가 나온다.
"""
import argparse, hashlib, hmac, json, os, sys

import mock_payment as mp

HERE = os.path.dirname(os.path.abspath(__file__))

# 계약 당사자 인증 태그용 모의 키(과제 전용, 공개). 7주차 HMAC 기준선 — 부인 방지 전자서명이 아니다.
PARTY_KEYS = {"buyer": b"meshkit-demo-buyer-key", "seller": b"meshkit-demo-seller-key"}

T0 = 1796036400  # 2026-11-30 20:00:00 KST. 재생 가능성을 위한 고정 시계 시작점


class FixedClock:
    def __init__(self, start):
        self.t = start

    def __call__(self):
        self.t += 1
        return self.t


def party_tag(role, body):
    return hmac.new(PARTY_KEYS[role], mp.canonical(body), hashlib.sha256).hexdigest()


def negotiation():
    # 관측 근거: 운영 R4 원장의 실제 settle 1건(비식별) — 계란 20구 1판이 7,443 credits에 정산됨.
    # 아래 협상 메시지와 합의는 그 관측치를 근거로 과제용으로 재구성한 것이다.
    observed = {
        "source": "R4 공개 원장 settle 1건, 읽기 전용 관측(구매자·가게 주소·해시 미포함)",
        "item_kind": "계란 20구 1판",
        "settled_amount_credits": 7443,
        "observed_market_fee_credits": 284,
        "note": "운영 시장 수수료(284)는 시장 규칙에 따른 값이다. 이 과제의 정산은 강의 mock_payment의 FEE_RATE 3%를 쓴다.",
    }
    messages = [
        {"turn": 1, "from": "buyer", "act": "request", "text": "계란 20구 1판, B등급 가격과 남은 기한 알려 주세요."},
        {"turn": 2, "from": "seller", "act": "offer", "unit_price": 8400, "qty": 1, "text": "B등급 8,400 credits, 남은 기한 48시간입니다."},
        {"turn": 3, "from": "buyer", "act": "counteroffer", "unit_price": 7400, "qty": 1, "text": "7,400이면 바로 사겠습니다."},
        {"turn": 4, "from": "seller", "act": "counteroffer", "unit_price": 7443, "qty": 1, "text": "원가·수수료 하한 때문에 7,443까지 가능합니다."},
        {"turn": 5, "from": "buyer", "act": "accept", "unit_price": 7443, "qty": 1, "text": "7,443에 1판 사겠습니다."},
    ]
    agreement = {
        "item": {"sku": "EGG-20-B", "name": "계란 20구 1판", "grade": "B"},
        "qty": 1,
        "unit_price": 7443,
        "total": 7443,
        "currency": "credits",
        "fee_rate": mp.FEE_RATE,
        "fee": round(7443 * mp.FEE_RATE),
        "parties": {"buyer": "user-agent-demo", "seller": "seller-agent-demo", "platform": "meshkit-mock-platform"},
        "accepted_by": ["buyer", "seller"],
        "accepted_at_turn": 5,
    }
    return observed, messages, agreement


def build_contract(agreement, messages, created_at):
    contract_id = "ctr-" + mp.digest(agreement)[:16]
    body = {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": contract_id,
        "parties": agreement["parties"],
        "item": agreement["item"],
        "offer": {
            "unit_price": agreement["unit_price"],
            "qty": agreement["qty"],
            "total": agreement["total"],
            "currency": agreement["currency"],
            "fee_rate": agreement["fee_rate"],
            "fee": agreement["fee"],
        },
        "terms": {"warranty_hours": 1, "delivery": "settle 시 인도"},
        "negotiation_hash": mp.digest({"messages": messages}),
        "created_at": created_at,
    }
    wrapper = {
        "body": body,
        "hash": mp.digest(body),
        "auth_tags": {role: party_tag(role, body) for role in ("buyer", "seller")},
        "signed_bytes": "canonical(body) = json.dumps(body, sort_keys=True, separators=(',',':'), ensure_ascii=False).encode('utf-8')",
    }
    return wrapper


def balances(ledger):
    return {a: ledger.balance(a) for a in ("user", "seller", "platform")}


def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def human_confirm(contract, decision, *, ask):
    # [보완 11/30] confirm 판정일 때 사람에게 묻는 문장과 답을 기록한다.
    body = contract["body"]
    prompt = (f"{body['item']['name']} {body['offer']['qty']}개 {body['offer']['total']:,} credits 결제는 "
              f"자동 한도를 넘거나 신뢰 판매자가 아닙니다. 진행할까요? [y/n] ")
    answer = ask(prompt) if decision == "confirm" else None
    return {"asked": decision == "confirm", "prompt": prompt if decision == "confirm" else None,
            "answer": answer, "answered_by": getattr(ask, "label", "console")}


def fixed_answer(value):
    # 재생·검증용 고정 응답(사람 입력 없이 같은 바이트를 재현하기 위함)
    def ask(_prompt):
        return value
    ask.label = f"replay_fixed:{value}"
    return ask


def console_answer(prompt):
    return input(prompt).strip().lower()[:1] or "n"


console_answer.label = "console"


def main(out_dir, contract_path=None, negotiation_path=None, ask=None):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(HERE, "mandate.json"), encoding="utf-8") as f:
        mandate = json.load(f)
    clock = FixedClock(T0)
    ledger = mp.Ledger(clock=clock)

    # 깨끗한 모의 원장: 시작 잔고. platform이 모의 화폐 발행 계정 역할을 해 세 계정 합은 0에서 출발한다.
    ledger.post("opening", {"user": 20000, "seller": 5000, "platform": -25000})
    opening = balances(ledger)

    if bool(contract_path) != bool(negotiation_path):
        raise ValueError("계약과 협상 파일을 함께 지정해야 합니다")
    if contract_path:
        with open(negotiation_path, encoding="utf-8") as stream:
            market = json.load(stream)
        with open(contract_path, "rb") as stream:
            contract_bytes = stream.read()
        wrapper = json.loads(contract_bytes)
        observed, messages, agreement = market["observed_basis"], market["messages"], market["agreement"]
    else:
        observed, messages, agreement = negotiation()
    tx = []
    tx.append({"step": 0, "kind": "opening_balances", "balances": opening,
               "balances_sum": sum(opening.values()), "entries": list(ledger.entries)})
    tx.append({"step": 1, "kind": "negotiation_agreement", "observed_basis": observed,
               "messages": messages, "agreement": agreement})

    if contract_path:
        contract_record = {"source": "market", "contract_file": os.path.relpath(contract_path, HERE),
                           "contract_file_sha256": hashlib.sha256(contract_bytes).hexdigest(),
                           "negotiation_file": os.path.relpath(negotiation_path, HERE),
                           "contract_id_equal": wrapper["body"]["contract_id"] == "ctr-" + mp.digest(agreement)[:16],
                           "contract_hash_equal": wrapper["hash"] == mp.digest(wrapper["body"])}
        clock()
    else:
        wrapper = build_contract(agreement, messages, clock())
        contract_record = {}
    tx.append({"step": 2, "kind": "signed_contract", "contract": wrapper, **contract_record})

    decision = mp.route_payment(wrapper, mandate)
    body = wrapper["body"]
    reasons = {
        "amount": body["offer"]["total"],
        "auto_limit": mandate["auto_limit"],
        "amount_within_auto_limit": body["offer"]["total"] <= mandate["auto_limit"],
        "seller": body["parties"]["seller"],
        "seller_trusted": body["parties"]["seller"] in mandate["trusted"],
        "seller_blocked": body["parties"]["seller"] in mandate["blocked"],
    }
    # 체크포인트: 한도를 넘는 같은 계약은 confirm으로 빠져 사람에게 y/n을 묻는지(탐침은 재생 고정 응답 n으로 미집행)
    probe = json.loads(json.dumps(wrapper))
    probe["body"]["offer"]["total"] = mandate["auto_limit"] + 1
    probe_decision = mp.route_payment(probe, mandate)
    probe_confirm = human_confirm(probe, probe_decision, ask=fixed_answer("n"))
    routing = {"step": 3, "kind": "routing", "function": "route_payment(signed_contract, mandate)",
               "mandate": mandate, "decision": decision, "reasons": reasons,
               "over_limit_probe": {"total": probe["body"]["offer"]["total"], "decision": probe_decision,
                                    "human_confirmation": probe_confirm, "executed": False}}
    tx.append(routing)
    if decision == "reject":
        write_jsonl(os.path.join(out_dir, "transaction.jsonl"), tx)
        raise SystemExit("mandate가 거절한 거래다(blocked)")
    if decision == "confirm":
        # [보완 11/30] 강의 LAB: confirm이면 콘솔에서 사람이 y/n을 입력한다. n이면 집행하지 않고 기록만 남긴다.
        routing["human_confirmation"] = human_confirm(wrapper, decision, ask=ask or console_answer)
        if routing["human_confirmation"]["answer"] != "y":
            write_jsonl(os.path.join(out_dir, "transaction.jsonl"), tx)
            raise SystemExit("사람 확인에서 거절돼 집행하지 않았다")

    before = balances(ledger)
    n0 = len(ledger.entries)
    event = mp.settle_and_receipt(ledger, wrapper)
    after = balances(ledger)
    txn_entries = ledger.entries[n0:]
    tx.append({"step": 4, "kind": "settlement", "txn_id": body["contract_id"],
               "payment": {"mode": "mock", "status": "settled", "amount": event["amount"], "fee": event["fee"]},
               "entries": txn_entries, "entries_sum": sum(e["delta"] for e in txn_entries),
               "balances_before": before, "balances_after": after,
               "balances_after_sum": sum(after.values()), "ledger_size": len(ledger.entries)})
    tx.append({"step": 5, "kind": "transaction_event", "event": event})
    write_jsonl(os.path.join(out_dir, "transaction.jsonl"), tx)

    # 제출물 2: 같은 txn의 전액 환불
    rf = []
    r_before = balances(ledger)
    m0 = len(ledger.entries)
    refund_event = mp.refund(ledger, event)
    r_after = balances(ledger)
    rev = ledger.entries[m0:]
    rf.append({"step": 1, "kind": "refund_input", "txn_id": event["contract_id"], "amount": event["amount"],
               "fee": event["fee"], "from_event_tag": event["platform_auth_tag"]})
    rf.append({"step": 2, "kind": "refund_entries", "txn_id": event["contract_id"],
               "original_entries": txn_entries, "reverse_entries": rev,
               "reverse_sum": sum(e["delta"] for e in rev),
               "balances_before": r_before, "balances_after": r_after,
               "balances_after_sum": sum(r_after.values()),
               "ledger_size_before": m0, "ledger_size_after": len(ledger.entries)})
    rf.append({"step": 3, "kind": "status_transition", "txn_id": event["contract_id"],
               "from": "settled", "to": refund_event["status"]})
    rf.append({"step": 4, "kind": "refund_event", "event": refund_event})
    rf.append({"step": 5, "kind": "check",
               "user_after_refund": r_after["user"], "user_before_transaction": before["user"],
               "seller_after_refund": r_after["seller"], "seller_before_transaction": before["seller"],
               "user_equal": r_after["user"] == before["user"], "seller_equal": r_after["seller"] == before["seller"],
               # [보완 11/30] 과제 요구 '한 줄 검산'을 로그 안에 문장으로도 남긴다.
               "line": (f"검산: 환불 후 user {r_after['user']:,} = 거래 전 user {before['user']:,} "
                        f"({r_after['user'] == before['user']}), 환불 후 seller {r_after['seller']:,} = "
                        f"거래 전 seller {before['seller']:,} ({r_after['seller'] == before['seller']})")})
    # [보완 11/30] 같은 정산 이벤트로 두 번째 환불을 요청하면 원장 변화 없이 거절돼야 한다.
    d_size, d_bal = len(ledger.entries), balances(ledger)
    try:
        mp.refund(ledger, event)
        d_result, d_reason = "accepted", None
    except mp.RefundRejected as exc:
        d_result, d_reason = "rejected", str(exc)
    rf.append({"step": 6, "kind": "duplicate_refund_attempt", "txn_id": event["contract_id"],
               "from_event_tag": event["platform_auth_tag"], "result": d_result, "reason": d_reason,
               "ledger_size_before": d_size, "ledger_size_after": len(ledger.entries),
               "balances_before": d_bal, "balances_after": balances(ledger)})
    write_jsonl(os.path.join(out_dir, "refund.jsonl"), rf)
    write_jsonl(os.path.join(out_dir, "ledger.jsonl"), ledger.entries)
    return tx, rf


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir", nargs="?", default=os.path.join(HERE, "logs"))
    parser.add_argument("--contract")
    parser.add_argument("--negotiation")
    args = parser.parse_args()
    main(args.out_dir, args.contract, args.negotiation)
