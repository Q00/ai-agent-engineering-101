"""추가 시험 3종 — 실행 출력은 logs/에 그대로 저장한다.

사용(폴더 안에서):
  python3 extra_checks.py confirm-no | tee logs/confirm-no.txt
  python3 extra_checks.py confirm-yes | tee logs/confirm-yes.txt
  python3 extra_checks.py tamper | tee logs/tamper.txt

confirm-no / confirm-yes: 실제 거래 계약을 복사해 금액만 12,000 credits(자동 한도 10,000 초과)로 바꾼 **시험용 계약**
(실제 거래 아님)을 다시 서명해 넣고, 사람 확인 질문에 n / y로 답했을 때 집행 여부를 본다.
tamper: 제출 로그 사본의 정산 이벤트 수수료를 바꿔 verify가 잡아내는지 본다. 제출 로그 원본은 건드리지 않는다.
"""
import json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mock_payment as mp
import run_transaction as rt

CONTRACT = os.path.join(HERE, "contracts", "ctr-49ad492cd4a4159c.json")
NEGOTIATION = os.path.join(HERE, "negotiation-market.json")


def over_limit_contract(path):
    with open(CONTRACT, encoding="utf-8") as f:
        w = json.load(f)
    offer = w["body"]["offer"]
    offer["unit_price"] = offer["total"] = 12000
    offer["fee"] = round(12000 * mp.FEE_RATE)
    w["hash"] = mp.digest(w["body"])
    w["auth_tags"] = {role: rt.party_tag(role, w["body"]) for role in ("buyer", "seller")}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(w, f, ensure_ascii=False)
    return w


def confirm(answer):
    with tempfile.TemporaryDirectory() as tmp:
        cpath = os.path.join(tmp, "over-limit-contract.json")
        w = over_limit_contract(cpath)
        print(f"시험용 계약(실제 거래 아님): total {w['body']['offer']['total']:,} credits, auto_limit 10,000")
        out = os.path.join(tmp, "out")
        try:
            rt.main(out, cpath, NEGOTIATION, ask=rt.fixed_answer(answer))
            result = "집행됨"
        except SystemExit as exc:
            result = f"중단: {exc}"
        tx = [json.loads(l) for l in open(os.path.join(out, "transaction.jsonl"), encoding="utf-8")]
        routing = tx[3]
        hc = routing.get("human_confirmation", {})
        print("라우팅 판정:", routing["decision"])
        print("사람에게 물은 문장:", hc.get("prompt"))
        print("사람 답:", hc.get("answer"))
        print("결과:", result)
        print("기록된 단계:", " → ".join(x["kind"] for x in tx))
        if result == "집행됨":
            s = tx[4]
            print("정산 항목:", {e["acct"]: e["delta"] for e in s["entries"]}, "합", s["entries_sum"])
            print("정산 후 잔고:", s["balances_after"], "합", s["balances_after_sum"])
        else:
            print("정산 단계 없음 — 장부에 거래 항목이 추가되지 않음")


def tamper():
    import verify as vf
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(os.path.join(HERE, "logs"), os.path.join(tmp, "logs"))
        p = os.path.join(tmp, "logs", "transaction.jsonl")
        os.chmod(p, 0o644)
        rows = [json.loads(l) for l in open(p, encoding="utf-8")]
        before = rows[5]["event"]["fee"]
        rows[5]["event"]["fee"] = before - 1
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"변조: 제출 로그 사본의 정산 이벤트 수수료 {before} → {before - 1}")
        vf.FAILS.clear()
        vf.verify_logs(os.path.join(tmp, "logs"))
        print("변조 검출 FAIL 수:", len(vf.FAILS), vf.FAILS)
        print("판정:", "변조 검출됨" if vf.FAILS else "검출 실패")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "confirm-no":
        confirm("n")
    elif mode == "confirm-yes":
        confirm("y")
    elif mode == "tamper":
        tamper()
    else:
        raise SystemExit("사용: python3 extra_checks.py confirm-no|confirm-yes|tamper")
