# 변조 검사 — 환불까지 끝난 거래 기록을 임시 폴더에 복사해 세 가지로 고친 뒤 verify.py에 넣는다.
# 원본 기록은 건드리지 않는다. 세 사본 모두 verify.py가 실패(종료 코드 1)해야 통과다.
#
#   python tamper_check.py logs/trade-auto.jsonl
import json
import subprocess
import sys
import tempfile
from pathlib import Path

rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8") if line.strip()]

price = json.loads(json.dumps(rows))
for r in price:
    if r["kind"] == "contract":
        r["data"]["body"]["offer"]["total"] //= 10

cases = {
    "계약 금액을 1/10로 고침": price,
    "원 결제 장부 묶음을 지움": [r for r in rows
                        if not (r["kind"] == "ledger" and r["data"]["why"] == "settle")],
    "마지막 줄(refunded 상태)을 잘라냄": rows[:-1],
}

caught = 0
with tempfile.TemporaryDirectory() as tmp:
    for i, (name, case) in enumerate(cases.items()):
        path = Path(tmp) / f"tampered-{i}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in case),
                        encoding="utf-8")
        out = subprocess.run([sys.executable, "verify.py", str(path)], capture_output=True, text=True)
        fails = [line for line in out.stdout.splitlines() if line.startswith("[FAIL]")]
        caught += out.returncode == 1
        print(f"\n## {name} -> verify 종료 코드 {out.returncode}, FAIL {len(fails)}개")
        print("\n".join(fails))

print(f"\n{caught}/{len(cases)} 변조를 잡았다")
sys.exit(0 if caught == len(cases) else 1)
