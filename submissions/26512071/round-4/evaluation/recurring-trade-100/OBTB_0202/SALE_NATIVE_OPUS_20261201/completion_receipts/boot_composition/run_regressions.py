import json, os, subprocess, sys, hashlib
from pathlib import Path
H = Path(__file__).resolve().parent
V = json.loads((H.parent / 'hold_identity_dispatch' / 'PARENT_FINAL_BOUNDARY_VERDICT.json').read_text(encoding='utf-8'))
found = []
def walk(x):
    if isinstance(x, dict):
        if isinstance(x.get('argv'), list) and x.get('cwd'):
            found.append(x)
        for v in x.values(): walk(v)
    elif isinstance(x, list):
        for v in x: walk(v)
walk(V)
seen, runs = set(), []
env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME') and not k.startswith('__PYVENV')}
od = H / 'regressions'; od.mkdir(exist_ok=True)
for e in found:
    key = json.dumps([e['argv'], e['cwd']])
    if key in seen: continue
    seen.add(key)
    i = len(runs)
    r = subprocess.run(e['argv'], cwd=e['cwd'], env=env, capture_output=True, text=True, timeout=900)
    (od / ('%02d.stdout.txt' % i)).write_text(r.stdout, encoding='utf-8')
    (od / ('%02d.stderr.txt' % i)).write_text(r.stderr, encoding='utf-8')
    runs.append({'i': i, 'argv': e['argv'], 'cwd': e['cwd'], 'exit': r.returncode, 'recorded_exit': e.get('exit', e.get('returncode'))})
res = {'distinct': len(runs), 'all_exit_0': all(r['exit'] == 0 for r in runs), 'runs': runs}
(H / 'REGRESSION_RESULT.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
print(json.dumps({'distinct': res['distinct'], 'all_exit_0': res['all_exit_0'], 'failed': [r['i'] for r in runs if r['exit']]}))
