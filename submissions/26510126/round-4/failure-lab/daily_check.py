"""09시 세션 교대 전 확인. 읽기만 하고 파일을 쓰지 않는다(snapshot_check는 임시 폴더에 쓴다).

    /opt/homebrew/bin/python3.15 failure-lab/daily_check.py            # 세 가지 확인
    /opt/homebrew/bin/python3.15 failure-lab/daily_check.py --full     # + 474 스냅샷 재현

모두 OK면 전날 세션을 done으로 닫아도 된다. FAIL이 있으면 새 세션의 첫 일로 그 차이를 메운다.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
KST = timezone(timedelta(hours=9))
LAB = Path(__file__).resolve().parent
ROOT = LAB.parent
results = []


def check(name, ok, detail):
    results.append(ok)
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {detail}")


handoff = LAB / 'HANDOFF-lab.md'
state = dict(re.findall(r'^(\w+): (.+)$', handoff.read_text(), re.M)) if handoff.exists() else {}
summary = json.loads((LAB / 'summary.json').read_text())
count = sum(1 for _ in open(LAB / 'incidents.jsonl'))

# 1. 인수인계 파일이 마지막 반영 뒤에 갱신됐나
if handoff.exists():
    newer = handoff.stat().st_mtime >= (LAB / 'incidents.jsonl').stat().st_mtime
    check('인수인계 갱신', newer, f"HANDOFF-lab.md {datetime.fromtimestamp(handoff.stat().st_mtime, KST):%m-%d %H:%M}, "
          f"incidents.jsonl {datetime.fromtimestamp((LAB / 'incidents.jsonl').stat().st_mtime, KST):%m-%d %H:%M}")
else:
    check('인수인계 갱신', False, 'HANDOFF-lab.md 없음')

# 2. 마지막 반영 때까지 받은편지함에 있던 줄(앞 inbox_entries줄)이 모두 반영됐나.
#    줄 머리의 시각은 사건 시각이라 반영 뒤에 이른 시각의 줄이 붙을 수 있으므로 시각으로 가르지 않는다.
entries = [l for l in (LAB / 'inbox.md').read_text().splitlines() if re.match(r'- (?:\[반영 [^\]]+\] )?\d\d/\d\d ', l)]
upto = int(state.get('inbox_entries', 0))
missed = [l for l in entries[:upto] if '[반영' not in l]
check('inbox 반영', 'inbox_entries' in state and not missed,   # 12/01: 반영 끝난 줄을 inbox-archive.md로 옮기면 0일 수 있다
      f"앞 {upto}줄 중 미반영 {len(missed)}줄, 그 뒤 새 줄 {max(0, len(entries) - upto)}줄(다음 반영 몫)"
      + (f": {missed[0][:50]}…" if missed else ''))

# 3. 인수인계의 숫자가 실제 산출물과 같은가
same = state.get('through') == summary.get('through') and state.get('incidents') == str(count)
check('지금 기준 일치', same, f"인수인계 {state.get('through')}·{state.get('incidents')}건 / 산출물 {summary.get('through')}·{count}건")

# 4. gen1-final이 그대로인가
files = sorted(f for f in (LAB / 'gen1-final').glob('*') if f.is_file())  # 하네스가 만드는 .claude/ 같은 폴더는 뺀다
digest = hashlib.sha1(''.join(f'{hashlib.sha1(f.read_bytes()).hexdigest()}  {f.relative_to(ROOT)}\n' for f in files).encode()).hexdigest()
check('gen1-final 고정', digest == state.get('gen1_final_sha'), f'{digest[:12]} / 기록 {state.get("gen1_final_sha", "없음")[:12]}')

if '--full' in sys.argv:
    with tempfile.TemporaryDirectory() as work:
        out = subprocess.run(['/opt/homebrew/bin/python3.15', str(LAB / 'snapshot_check.py'), work],
                             cwd=ROOT, capture_output=True, text=True).stdout
    check('474 스냅샷', '사건 474 개입 179' in out and out.count('동일') == 4, out.strip().splitlines()[-1] if out else '실행 실패')

# 5. 길면 문제가 되는 파일(structural-risks.md 1번 표). 가게 쪽 일이라 결과 판정에는 넣지 않고 경고만 한다.
LIMITS = [('notes.md', 3000, '다음 실행은 끝 3,000자만 봄'),
          ('tools/customer_handler/logic.py', 8000, '모델 출력 4,000토큰 안에 forge 인자로 다시 낼 수 있는 크기'),
          ('failure-lab/extract.py', 120_000, '다음 세션이 읽을 수 있는 크기')]
for rel, limit, why in LIMITS:
    path = ROOT / rel
    size = len(path.read_text(encoding='utf-8')) if path.exists() else 0
    print(f"{'WARN' if size > limit else 'OK  '} 길이 {rel}: {size:,}자 / 한도 {limit:,}({why})")
try:
    goal = len(json.loads((ROOT / 'agent.json').read_text())['goal'])
    print(f"{'WARN' if goal > 5000 else 'OK  '} 길이 goal: {goal:,}자 / 한도 5,000(규칙 충돌 대조는 structural-risks.md 2번 표)")
except (OSError, KeyError, ValueError):
    print('WARN 길이 goal: agent.json을 읽지 못함')

print('결과:', 'done으로 닫아도 됨' if all(results) else '차이를 먼저 메울 것')
sys.exit(0 if all(results) else 1)
