"""verify.py가 변조를 잡는지 본다. 원본 기록은 건드리지 않고 임시 사본만 고친다.

  python tamper_test.py logs/trade-record.jsonl

case A: settle 항목의 seller delta를 +1000 (체인은 그대로) -> 체인 FAIL
case B: 같은 변조 뒤 체인 해시를 전부 다시 계산 (파일 통째 재작성)
        -> 체인은 PASS, 장부 규칙·합 0·--head 검사에서 FAIL
case C: refunded 이벤트 금액을 바꾸고 체인 재계산 -> platform_auth_tag FAIL
세 경우 모두 verify가 종료 코드 1을 내야 통과.
"""
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout

import verify
from mock_payment import canonical
from record import GENESIS, line_hash


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def rechain(lines):
    prev = GENESIS
    for ln in lines:
        ln["prev"] = prev
        ln["hash"] = line_hash(ln)
        prev = ln["hash"]


def run(lines, head):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
        for ln in lines:
            f.write(canonical(ln).decode() + "\n")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = verify.main([f.name, "--head", head])
    os.unlink(f.name)
    fails = [x for x in buf.getvalue().splitlines() if x.startswith("FAIL")]
    return code, fails


def main(path):
    orig = load(path)
    head = orig[-1]["hash"]
    ok_all = True

    def case(name, mutate, do_rechain):
        nonlocal ok_all
        lines = json.loads(json.dumps(orig))
        mutate(lines)
        if do_rechain:
            rechain(lines)
        code, fails = run(lines, head)
        print(f"== case {name}: verify exit {code}, {len(fails)} FAIL")
        for x in fails:
            print("   " + x)
        ok_all &= code == 1

    def seller_plus_1000(lines):
        for ln in lines:
            if ln["kind"] == "ledger_post" and ln["data"]["kind"] == "settle":
                for e in ln["data"]["entries"]:
                    if e["acct"] == "seller":
                        e["delta"] += 1000
                return

    def refund_amount(lines):
        for ln in lines:
            if ln["kind"] == "event" and ln["data"]["event"] == "refunded":
                ln["data"]["amount"] -= 1000
                return

    case("A seller +1000, chain untouched", seller_plus_1000, False)
    case("B seller +1000, chain recomputed", seller_plus_1000, True)
    case("C refunded amount -1000, chain recomputed", refund_amount, True)
    print("tamper test", "PASS: every case rejected" if ok_all else "FAIL: a case was accepted")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
