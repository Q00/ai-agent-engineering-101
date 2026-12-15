# TASK copy of CONTINUE_1575716834458468373/tools/rerun_suites.py (unchanged logic; T resolves to this TASK).
"""Adapted from SINGLE_QUOTE_20261127/tools/rerun_existing.py (same interpreter, modules, cwd=ROOT); outputs only under
this TASK (raw/suite_*.txt, SUITES.json). Original test files are not modified. baseline = live root modules,
candidate = TASK/candidate first on sys.path."""
from pathlib import Path
import os, sys, subprocess, json
T = Path(__file__).resolve().parents[1]; E = T.parent; R = E.parents[1]; SCRIPTS = R.parents[2] / 'scripts/round4'
PY = str(R / '.venv/Scripts/python.exe')
mods35 = ['test_parent_native_financial_safety', 'test_parent_sold_journal_quote', 'test_c2_vertical', 'test_b1_restock_price',
          'test_parent_new_lot_price_gate', 'test_parent_operational_scripts', 'test_c3_refresh_caller', 'test_opus_facts_01']
env = {k: v for k, v in os.environ.items() if k.upper() not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONUSERBASE', '__PYVENV_LAUNCHER__')}
env.update(PYTHONNOUSERSITE='1', PYTHONUTF8='1'); (T / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(T / 'tmp')
(T / 'raw').mkdir(exist_ok=True)
only = set(sys.argv[1:])
out = {}
runs = [('baseline35', mods35, []), ('candidate35', mods35, [str(T / 'candidate')]),
        ('guard27_baseline', ['test_recurring_trade_guard'], []),
        ('guard27_candidate', ['test_recurring_trade_guard'], [str(T / 'candidate')]),
        ('owned_quote_guard', ['test_quote_guard'], [str(T / 'candidate'), str(T / 'tests')])]
for mode, mods, pre in runs:
    if only and mode not in only:
        continue
    code = (f"import sys,unittest; sys.path[:0]={pre + [str(R), str(E), str(SCRIPTS)]!r}; import recurring_trade_runtime as rt; "
            f"print('RUNTIME_PATH='+rt.__file__,flush=True); s=unittest.defaultTestLoader.loadTestsFromNames({mods!r}); "
            f"ids=[]; f=lambda x: [f(y) for y in x] if isinstance(x,unittest.TestSuite) else ids.append(x.id()); f(s); "
            f"print('UNIQUE_IDS=%d'%len(set(ids)),flush=True); r=unittest.TextTestRunner(verbosity=2).run(s); sys.exit(not r.wasSuccessful())")
    args = [PY, '-c', code]
    p = subprocess.run(args, cwd=R, env=env, capture_output=True, text=True, encoding='utf-8', timeout=900)
    (T / 'raw' / f'suite_{mode}.txt').write_text(p.stdout + '\n' + p.stderr, encoding='utf-8')
    tail = [l for l in p.stderr.splitlines() if l.startswith(('Ran ', 'OK', 'FAILED'))]
    fails = [l for l in p.stderr.splitlines() if l.startswith(('FAIL:', 'ERROR:'))]
    uniq = [l for l in p.stdout.splitlines() if l.startswith('UNIQUE_IDS=')]
    out[mode] = {'argv': args, 'cwd': str(R), 'interpreter': PY, 'returncode': p.returncode, 'summary': tail, 'failures': fails,
                 'unique_testcase_ids': int(uniq[0].split('=')[1]) if uniq else None,
                 'runtime_path': [l for l in p.stdout.splitlines() if l.startswith('RUNTIME_PATH=')],
                 'stdout_stderr': f'raw/suite_{mode}.txt'}
prev = json.loads((T / 'SUITES.json').read_text(encoding='utf-8')) if (T / 'SUITES.json').exists() and only else {}
prev.update(out)
(T / 'SUITES.json').write_text(json.dumps(prev, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps({k: (v['returncode'], v['unique_testcase_ids'], v['summary'], v['failures']) for k, v in out.items()},
                 ensure_ascii=False, indent=1))
