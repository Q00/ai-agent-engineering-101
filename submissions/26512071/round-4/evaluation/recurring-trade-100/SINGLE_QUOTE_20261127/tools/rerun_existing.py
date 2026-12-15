"""원 35(baseline=live root, candidate=TASK/candidate 우선)와 guard27을 재실행. 원 테스트 파일 수정 없음. TASK에 영수증."""
from pathlib import Path
import os, sys, subprocess, json, re
T = Path(__file__).resolve().parents[1]; E = T.parent; R = E.parents[1]; SCRIPTS = R.parents[2] / 'scripts/round4'
PY = str(R / '.venv/Scripts/python.exe')
mods35 = ['test_parent_native_financial_safety', 'test_parent_sold_journal_quote', 'test_c2_vertical', 'test_b1_restock_price',
          'test_parent_new_lot_price_gate', 'test_parent_operational_scripts', 'test_c3_refresh_caller', 'test_opus_facts_01']
env = {k: v for k, v in os.environ.items() if k.upper() not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONUSERBASE', '__PYVENV_LAUNCHER__')}
env.update(PYTHONNOUSERSITE='1', PYTHONUTF8='1'); (T / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(T / 'tmp')
out = {}
runs = [('baseline', mods35, []), ('candidate', mods35, [str(T / 'candidate')]), ('guard27', ['test_recurring_trade_guard'], []),
        ('owned_single_quote', ['test_single_quote'], [str(T / 'candidate'), str(T / 'tests')]),
        ('forged_v1_semantics', ['test_forged_v1_semantics'], [str(T / 'tests')]),
        ('forged_v2_semantics', ['test_forged_v2_semantics'], [str(T / 'tests')])]
for mode, mods, pre in runs:
    code = (f"import sys,unittest; sys.path[:0]={pre + [str(R), str(E), str(SCRIPTS)]!r}; import recurring_trade_runtime as rt; "
            f"print('RUNTIME_PATH='+rt.__file__,flush=True); s=unittest.defaultTestLoader.loadTestsFromNames({mods!r}); "
            f"ids=[]; f=lambda x: [f(y) for y in x] if isinstance(x,unittest.TestSuite) else ids.append(x.id()); f(s); "
            f"print('UNIQUE_IDS=%d'%len(set(ids)),flush=True); r=unittest.TextTestRunner(verbosity=2).run(s); sys.exit(not r.wasSuccessful())")
    args = [PY, '-c', code]
    p = subprocess.run(args, cwd=R, env=env, capture_output=True, text=True, encoding='utf-8', timeout=600)
    (T / 'raw' / f'rerun_{mode}.txt').write_text(p.stdout + '\n' + p.stderr, encoding='utf-8')
    tail = [l for l in p.stderr.splitlines() if l.startswith(('Ran ', 'OK', 'FAILED'))]
    fails = [l for l in p.stderr.splitlines() if l.startswith(('FAIL:', 'ERROR:'))]
    uniq = [l for l in p.stdout.splitlines() if l.startswith('UNIQUE_IDS=')]
    out[mode] = {'argv': args, 'cwd': str(R), 'interpreter': PY, 'returncode': p.returncode, 'summary': tail, 'failures': fails,
                 'unique_testcase_ids': int(uniq[0].split('=')[1]) if uniq else None,
                 'executions_incl_subtests_reported': tail[0] if tail else None,
                 'runtime_path': [l for l in p.stdout.splitlines() if l.startswith('RUNTIME_PATH=')],
                 'stdout_stderr': f'raw/rerun_{mode}.txt'}
(T / 'RERUN_EXISTING.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps({k: (v['returncode'], v['unique_testcase_ids'], v['summary'], v['failures']) for k, v in out.items()}, ensure_ascii=False))
