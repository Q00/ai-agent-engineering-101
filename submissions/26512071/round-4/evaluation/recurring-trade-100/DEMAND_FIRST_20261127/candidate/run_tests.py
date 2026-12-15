"""Runner: pins candidate first on sys.path, asserts the imported runtime is the candidate, writes TEST_RESULTS.json
and PROOF.json from the actual run. Usage (cwd = task folder, PYTHONPATH unset):
  <ROOT>/.venv/Scripts/python.exe -I candidate/run_tests.py"""
import json, sys, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT.parents[2] / 'scripts' / 'round4')]
import recurring_trade_runtime as rt
import demand_facts as df
assert Path(rt.__file__).resolve() == HERE / 'recurring_trade_runtime.py', rt.__file__
assert Path(df.__file__).resolve() == HERE / 'demand_facts.py', df.__file__
import market_runtime as mr
assert Path(mr.__file__).resolve() == HERE / 'market_runtime.py', mr.__file__
import test_demand_first as T
import test_consumer_bridge as B

suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(T),
                            unittest.defaultTestLoader.loadTestsFromModule(B)])
names = [t.id() for m in suite for s in m for t in s]
res = unittest.TextTestRunner(verbosity=2).run(suite)
bad = {t.id(): tb[-600:] for t, tb in res.failures + res.errors}
out = {'at': time.time(), 'python': sys.version, 'runtime_file': rt.__file__, 'market_runtime_file': mr.__file__,
       'demand_facts_file': df.__file__, 'ran': res.testsRun,
       'failed': sorted(bad), 'details': bad, 'tests': {n: ('FAIL' if n in bad else 'ok') for n in names}}
try:                                                   # real live status (read-only) -> final prompt length
    st = rt.status(ROOT)
    rules = df.rules({'ids': {}, 'total': 0, 'omitted': []})
    out['live_status_prompt_len_with_demand_rules'] = len(rt.prompt(st, rules))
except Exception as e:
    out['live_status_prompt_len_with_demand_rules'] = 'error:%s:%s' % (type(e).__name__, e)
(HERE / 'TEST_RESULTS.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
(HERE / 'PROOF.json').write_text(json.dumps(dict(T.PROOF, **B.PROOF, generated_by='actual run_tests.py execution',
                                                 at=out['at']), indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps({k: out[k] for k in ('ran', 'failed', 'live_status_prompt_len_with_demand_rules')}))
sys.exit(1 if bad else 0)
