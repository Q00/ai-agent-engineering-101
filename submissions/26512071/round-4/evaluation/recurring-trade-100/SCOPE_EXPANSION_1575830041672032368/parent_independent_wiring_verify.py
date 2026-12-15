"""Independent parent acceptance runner. Stage-only receipts; no install/network/pay/forge.
Does NOT refresh authority, candidate or acceptance pins. Captures real subprocess returncodes.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import time

S = Path(__file__).resolve().parent
R = S.parents[2]
P = str(R / '.venv/Scripts/python.exe')
FOUR = ['recurring_trade_runtime.py', 'market_runtime.py', 'conditional_restock.py', 'demand_facts.py']
BASE = dict(zip(FOUR, ['9133500ebe0621598872f08fe3c9b323218edf10792ba348335b25cdee371764', '8a21dc7a7dc204824bda0ab31ff97ee7c4cc48cb570e4852de79813f8f1ed7ef', '54f3c228bdb92f76314dd4df91f02bf5fa5b2b786f3e4c70af1cb2b0d1beb97a', 'f60b3f0dfb593c21fcc8850b1ad382adaae1400a67d6b322eb29fb917072dca8']))
ENV = dict(os.environ)
for k in ['PYTHONHOME', 'PYTHONPATH', 'PYTHONUSERBASE', 'PYTHONSTARTUP', 'PYTHONINSPECT']:
    ENV.pop(k, None)
ENV['PYTHONNOUSERSITE'] = '1'
ENV['PYTHONIOENCODING'] = 'utf-8'
ENV['PATH'] = str(R / '.venv/Scripts') + os.pathsep + ENV.get('PATH', '')

def h(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def manifest():
    paths = sorted(set(list(S.glob('*.py')) + list((S / 'candidate').glob('*.py'))))
    return {str(p.relative_to(S)).replace('\\', '/'): h(p) for p in paths}

def run(name, argv, env=None):
    p = subprocess.run(argv, cwd=R, env=env or ENV, text=True, encoding='utf-8', errors='replace', capture_output=True, timeout=900)
    f = S / ('PARENT_INDEPENDENT_' + name + '.txt')
    f.write_text(p.stdout + '\n--- stderr ---\n' + p.stderr, encoding='utf-8')
    m = re.search(r'Ran (\d+) tests?', p.stderr)
    return {'name': name, 'argv': argv, 'cwd': str(R), 'exit': p.returncode, 'ran': int(m[1]) if m else None, 'output': f.name, 'sha256': h(f)}

if __name__ == '__main__':
    before = manifest()
    runs = [run('compile', [P, '-s', '-m', 'py_compile'] + [str(S / n) for n in before])]
    suites = [('original_guard', R / 'evaluation/recurring-trade-100/test_recurring_trade_guard.py'), ('scope_amendment', S / 'test_scope_amendment.py'), ('scope_routing', S / 'test_scope_routing.py'), ('scope_forge_gate', S / 'test_scope_forge_gate.py'), ('owned_integration', S / 'test_owned_integration.py'), ('wiring_candidate', S / 'test_wiring_candidate.py')]
    for name, path in suites:
        runs.append(run(name, [P, '-s', str(path), '-v']))
    runs.append(run('scope_apply_check', [P, '-s', str(S / 'scope_apply.py'), '--check']))
    e = dict(ENV, PYTHONPATH=str(R) + os.pathsep + str(R.parents[2] / 'scripts/round4'))
    runs.append(run('candidate_launch_preflight', [P, '-s', str(S / 'scope_launch_candidate.py'), '--preflight'], e))
    after = manifest()
    baseline = json.loads((S / 'SOURCE_BASELINE.json').read_text(encoding='utf-8'))
    root_hashes = {n: h(R / n) for n in BASE}
    baseline_drift = {n: {'expected': v['sha256'], 'actual': h(R / n)} for n, v in baseline['files'].items() if h(R / n) != v['sha256']}
    candidate_changed = {n: h(S / 'candidate' / n) != BASE[n] for n in BASE}
    staged_drift = {n: {'before': before.get(n), 'after': after.get(n)} for n in before.keys() | after.keys() if before.get(n) != after.get(n)}
    pins = json.loads((S / 'WIRING_STAGED_PINS.json').read_text(encoding='utf-8'))
    pin_mismatch = {n: {'expected': v, 'actual': h(S / n)} for n, v in pins.items() if not (S / n).is_file() or h(S / n) != v}
    a = json.loads((S / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json').read_text(encoding='utf-8'))
    report = {'schema': 'parent-independent-wiring-verification-v1', 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'runs': runs, 'source_sha256': after, 'root_hashes': root_hashes, 'root_originals_preserved': root_hashes == BASE, 'baseline_drift': baseline_drift, 'four_actual_candidate_deltas': candidate_changed, 'staged_drift_during_verification': staged_drift, 'staged_pin_mismatch': pin_mismatch, 'initial_launch_accepted': a['accepted'], 'execution_accepted': a['execution_accepted'], 'sum_test_executions': sum(x['ran'] or 0 for x in runs), 'not_live_or_official_tool_success': True}
    report['ok'] = all(x['exit'] == 0 for x in runs) and not baseline_drift and not staged_drift and not pin_mismatch and all(candidate_changed.values()) and root_hashes == BASE and a['accepted'] is False and a['execution_accepted'] is False
    out = S / 'PARENT_INDEPENDENT_WIRING_VERIFICATION.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'source_sha256'}, ensure_ascii=True, indent=2))
    sys.exit(0 if report['ok'] else 1)
