"""13주차 제출 로그 검증기. 폴더 안에서: python3 verify.py

1) 제출 로그(logs/transaction.jsonl, logs/refund.jsonl)를 읽기 전용으로 열어 규칙대로 진행됐는지 독립 확인한다.
2) 깨끗한 임시 폴더에서 run_transaction.py로 거래→환불을 다시 실행하고, 결과가 제출 로그와 바이트 단위로 같은지 비교한다.
하나라도 어긋나면 FAIL을 찍고 종료 코드 1.
"""
import hashlib, hmac, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mock_payment as mp
import run_transaction as rt

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def schema_ok(obj, sch):
    # 표준 라이브러리만 쓰는 최소 JSON Schema 검사(type·required·properties·const·enum)
    t = sch.get("type")
    types = {"object": dict, "string": str, "integer": int, "number": (int, float)}
    if t and not isinstance(obj, types[t]):
        return False
    if t == "integer" and isinstance(obj, bool):
        return False
    if "const" in sch and obj != sch["const"]:
        return False
    if "enum" in sch and obj not in sch["enum"]:
        return False
    if isinstance(obj, dict):
        if any(k not in obj for k in sch.get("required", [])):
            return False
        for k, sub in sch.get("properties", {}).items():
            if k in obj and not schema_ok(obj[k], sub):
                return False
    return True


def verify_logs(log_dir):
    tx = load(os.path.join(log_dir, "transaction.jsonl"))
    rf = load(os.path.join(log_dir, "refund.jsonl"))
    with open(os.path.join(HERE, "mandate.json"), encoding="utf-8") as f:
        mandate = json.load(f)
    with open(os.path.join(HERE, "schemas", "transaction-contract.v1.schema.json"), encoding="utf-8") as f:
        c_schema = json.load(f)
    with open(os.path.join(HERE, "schemas", "transaction-event.v1.schema.json"), encoding="utf-8") as f:
        e_schema = json.load(f)

    print("== 제출물 1: 완결 거래 ==")
    kinds = [r["kind"] for r in tx]
    check("다섯 걸음 순서", kinds == ["opening_balances", "negotiation_agreement", "signed_contract",
                                    "routing", "settlement", "transaction_event"], " → ".join(kinds))
    opening, nego, contract, routing, settle, ev = tx
    check("시작 잔고 합 0", opening["balances_sum"] == 0 == sum(opening["balances"].values()), str(opening["balances"]))

    ag = nego["agreement"]
    check("합의를 양측이 수락", ag["accepted_by"] == ["buyer", "seller"] and any(m["act"] == "accept" for m in nego["messages"]))
    w = contract["contract"]
    body = w["body"]
    check("계약 스키마", schema_ok(w, c_schema))
    check("계약 해시 재계산", mp.digest(body) == w["hash"], w["hash"][:16])
    for role in ("buyer", "seller"):
        tag = hmac.new(rt.PARTY_KEYS[role], mp.canonical(body), hashlib.sha256).hexdigest()
        check(f"계약 auth_tag({role})", hmac.compare_digest(tag, w["auth_tags"][role]))
    same = (body["item"] == ag["item"] and body["parties"] == ag["parties"]
            and body["offer"]["total"] == ag["total"] == ag["unit_price"] * ag["qty"]
            and body["offer"]["fee"] == ag["fee"] and body["offer"]["fee_rate"] == ag["fee_rate"]
            and body["offer"]["currency"] == ag["currency"])
    check("합의 = 계약 내용", same)
    if contract.get("source") == "market":
        path = os.path.join(HERE, contract["contract_file"])
        with open(path, "rb") as stream:
            contract_bytes = stream.read()
        check("계약 파일 SHA256과 입력 동일", hashlib.sha256(contract_bytes).hexdigest() == contract["contract_file_sha256"] and json.loads(contract_bytes) == w)
        check("협상 계약 ID·해시 동일", contract["contract_id_equal"] and contract["contract_hash_equal"] and body["contract_id"] == "ctr-" + mp.digest(ag)[:16])
        check("협상 기록 해시 = 계약 negotiation_hash", mp.digest(nego["messages"]) == body["negotiation_hash"])
        check("실제 정산가 = 합의 금액", nego["observed_basis"]["settled_amount_credits"] == ag["total"])
        generated = subprocess.run(["node", os.path.join(HERE, "app", "make_contract_cli.js"),
                                    os.path.join(HERE, contract["negotiation_file"])],
                                   capture_output=True, text=True, check=True)
        check("미니앱 JS 생성 계약 = 결제 입력", json.loads(generated.stdout) == w)
    else:
        check("협상 기록 해시 = 계약 negotiation_hash", mp.digest({"messages": nego["messages"]}) == body["negotiation_hash"])

    check("mandate 세 필드", all(k in mandate for k in ("auto_limit", "trusted", "blocked")))
    check("공개 mandate = 로그 mandate", routing["mandate"] == mandate)
    dec = mp.route_payment(w, mandate)
    check("route_payment 재호출 = 로그 판정", dec == routing["decision"], dec)
    probe = json.loads(json.dumps(w)); probe["body"]["offer"]["total"] = mandate["auto_limit"] + 1
    check("한도 초과 탐침은 confirm·미집행", mp.route_payment(probe, mandate) == "confirm" == routing["over_limit_probe"]["decision"]
          and routing["over_limit_probe"]["executed"] is False)
    hc = routing["over_limit_probe"].get("human_confirmation") or {}
    check("confirm 경로가 사람에게 y/n을 묻고 n이면 미집행", hc.get("asked") is True and "[y/n]" in (hc.get("prompt") or "")
          and hc.get("answer") == "n" and routing["over_limit_probe"]["executed"] is False, str(hc.get("prompt")))

    amount, fee = body["offer"]["total"], round(body["offer"]["total"] * mp.FEE_RATE)
    moves = {e["acct"]: e["delta"] for e in settle["entries"]}
    check("정산 항목 공식", moves == {"user": -amount, "seller": amount - fee, "platform": fee}, str(moves))
    check("정산 항목 txn_id = 계약 ID", all(e["txn"] == body["contract_id"] for e in settle["entries"]))
    check("정산 항목 합 0", sum(moves.values()) == 0 == settle["entries_sum"])
    after = {a: settle["balances_before"][a] + moves[a] for a in moves}
    check("정산 후 잔고 재계산", after == settle["balances_after"], str(after))
    check("정산 후 세 계정 합 0", sum(after.values()) == 0 == settle["balances_after_sum"])
    check("정산 전 잔고 = 시작 잔고", settle["balances_before"] == opening["balances"])

    e = ev["event"]
    check("이벤트 스키마", schema_ok(e, e_schema))
    check("이벤트가 계약 ID·해시 참조", e["contract_id"] == body["contract_id"] and e["contract_hash"] == w["hash"])
    check("이벤트 금액·수수료 = 장부", e["amount"] == amount and e["fee"] == fee)
    unsigned = {k: v for k, v in e.items() if k != "platform_auth_tag"}
    check("이벤트 HMAC 검증", hmac.compare_digest(mp.auth_tag(unsigned), e["platform_auth_tag"]))

    print("== 제출물 2: 같은 거래 전액 환불 ==")
    rk = [r["kind"] for r in rf]
    check("환불 단계 순서", rk == ["refund_input", "refund_entries", "status_transition", "refund_event", "check",
                                "duplicate_refund_attempt"], " → ".join(rk))
    rin, rent, rst, rev, rchk, rdup = rf
    check("환불 입력 = 원 거래(txn_id·amount·fee)", (rin["txn_id"], rin["amount"], rin["fee"]) == (e["contract_id"], e["amount"], e["fee"]))
    check("원 정산 세 행 보존", rent["original_entries"] == settle["entries"])
    back = {x["acct"]: x["delta"] for x in rent["reverse_entries"]}
    check("반대 세 행 추가(같은 txn_id)", len(rent["reverse_entries"]) == 3 and all(x["txn"] == e["contract_id"] for x in rent["reverse_entries"])
          and back == {"user": amount, "seller": -(amount - fee), "platform": -fee}, str(back))
    check("반대 항목 합 0", sum(back.values()) == 0 == rent["reverse_sum"])
    check("원장 행 수 증가만(삭제 없음)", rent["ledger_size_after"] == rent["ledger_size_before"] + 3 == settle["ledger_size"] + 3)
    r_after = {a: rent["balances_before"][a] + back[a] for a in back}
    check("환불 후 잔고 재계산", r_after == rent["balances_after"], str(r_after))
    check("환불 후 세 계정 합 0", sum(r_after.values()) == 0 == rent["balances_after_sum"])
    check("상태 settled → refunded", rst["from"] == "settled" and rst["to"] == "refunded" == rev["event"]["status"])
    re_ = rev["event"]
    check("환불 이벤트 스키마", schema_ok(re_, e_schema))
    check("환불 이벤트가 원 정산 태그·계약 참조", re_["refunds_event_tag"] == e["platform_auth_tag"]
          and re_["contract_id"] == e["contract_id"] and re_["contract_hash"] == e["contract_hash"])
    unsigned = {k: v for k, v in re_.items() if k != "platform_auth_tag"}
    check("환불 이벤트 HMAC 검증", hmac.compare_digest(mp.auth_tag(unsigned), re_["platform_auth_tag"]))
    ub, sb = settle["balances_before"]["user"], settle["balances_before"]["seller"]
    print(f"검산: 환불 후 user 잔고 {r_after['user']} = 거래 전 user 잔고 {ub} → {r_after['user'] == ub}; "
          f"환불 후 seller 잔고 {r_after['seller']} = 거래 전 seller 잔고 {sb} → {r_after['seller'] == sb}")
    check("환불 후 user·seller = 거래 전", r_after["user"] == ub and r_after["seller"] == sb and rchk["user_equal"] and rchk["seller_equal"])
    expect = (f"검산: 환불 후 user {r_after['user']:,} = 거래 전 user {ub:,} ({r_after['user'] == ub}), "
              f"환불 후 seller {r_after['seller']:,} = 거래 전 seller {sb:,} ({r_after['seller'] == sb})")
    check("로그 안 한 줄 검산 문장 = 재계산", rchk.get("line") == expect, str(rchk.get("line")))

    print("== 보완: 같은 거래 두 번째 환불 ==")
    check("두 번째 환불 거절(같은 정산 이벤트)", rdup["result"] == "rejected" and rdup["from_event_tag"] == e["platform_auth_tag"], str(rdup["reason"]))
    check("두 번째 시도 전후 원장 9행 유지", rdup["ledger_size_before"] == rdup["ledger_size_after"] == rent["ledger_size_after"] == 9,
          f"{rdup['ledger_size_before']} → {rdup['ledger_size_after']}")
    check("두 번째 시도 전후 세 잔고 동일", rdup["balances_before"] == rdup["balances_after"] == rent["balances_after"], str(rdup["balances_after"]))
    # 로그를 믿지 않고 직접 재현: 로그의 원장 9행으로 장부를 세우고 같은 정산 이벤트로 환불을 다시 호출
    led = mp.Ledger(clock=lambda: 0)
    led.entries = [dict(x) for x in opening["entries"] + settle["entries"] + rent["reverse_entries"]]
    snap = (len(led.entries), {a: led.balance(a) for a in ("user", "seller", "platform")})
    try:
        mp.refund(led, e); again = "accepted"
    except mp.RefundRejected:
        again = "rejected"
    except ValueError as exc:  # 변조된 이벤트 등: 중단하지 않고 FAIL로 집계한다
        again = f"오류({exc})"
    check("독립 재현: 두 번째 환불 거절·원장 무변화", again == "rejected"
          and snap == (len(led.entries), {a: led.balance(a) for a in ("user", "seller", "platform")}), f"{again}, {snap[0]}행")


def main():
    submitted = os.path.join(HERE, "logs")
    print("[1] 제출 로그 검증 (읽기 전용): logs/")
    verify_logs(submitted)
    live_path = os.path.join(HERE, "evidence", "live-miniapp-call.json")
    if os.path.exists(live_path):
        print("[1b] 운영 미니앱 실제 호출 증거 대조")
        with open(live_path, encoding="utf-8") as f:
            live = json.load(f)
        call = live["react_call"]
        first = load(os.path.join(submitted, "transaction.jsonl"))[2]
        with open(os.path.join(HERE, first["contract_file"]), encoding="utf-8") as f:
            contract = json.load(f)
        check("운영 미니앱 에이전트가 app_make_contract를 인자 없이 호출", call["action"] == "app_make_contract" and call["args"] == {})
        check("미니앱 반환 계약 = 결제에 넣은 계약 파일", json.loads(call["observation"]) == contract == first["contract"],
              contract["body"]["contract_id"])
    print("[2] 깨끗한 모의 원장에서 재생 후 비교")
    with tempfile.TemporaryDirectory() as tmp:
        first = load(os.path.join(submitted, "transaction.jsonl"))[2]
        if first.get("source") == "market":
            rt.main(tmp, os.path.join(HERE, first["contract_file"]), os.path.join(HERE, first["negotiation_file"]))
        else:
            rt.main(tmp)
        for name in ("transaction.jsonl", "refund.jsonl", "ledger.jsonl"):
            with open(os.path.join(tmp, name), "rb") as a, open(os.path.join(submitted, name), "rb") as b:
                check(f"재생 결과 = 제출 {name}", a.read() == b.read())
        verify_logs(tmp)
    print("RESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAIL: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
