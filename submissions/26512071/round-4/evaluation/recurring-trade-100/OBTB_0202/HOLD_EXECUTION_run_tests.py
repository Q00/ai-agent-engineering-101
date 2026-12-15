"""Task-local runner: python HOLD_EXECUTION_run_tests.py <module>... ; writes HOLD_EXECUTION_TESTS_<tag>.txt."""
import io
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
R4 = HERE.parents[2]
PATHS = [str(HERE), str(R4), str(HERE.parent), str(HERE.parent / 'SCOPE_EXPANSION_1575830041672032368'),
         str(R4.parents[2] / 'scripts' / 'round4')]
os.environ['TMPDIR'] = str(HERE / 'HOLD_EXECUTION_fixture_tmp')
import tempfile
tempfile.tempdir = os.environ['TMPDIR']
Path(os.environ['TMPDIR']).mkdir(parents=True, exist_ok=True)
os.environ.setdefault('HOLD_EXECUTION_EVIDENCE', str(HERE / 'HOLD_EXECUTION_POSITIVE_EVIDENCE.json'))
os.chdir(HERE)
sys.path[:0] = PATHS
tag, mods = sys.argv[1], sys.argv[2:]
flat = lambda s: [s] if isinstance(s, unittest.TestCase) else [t for c in s for t in flat(c)]
groups = {m: flat(unittest.defaultTestLoader.loadTestsFromName(m)) for m in mods}
tests = {t.id(): t for ts in groups.values() for t in ts}
buf = io.StringIO()
r = unittest.TextTestRunner(stream=buf, verbosity=2).run(unittest.TestSuite(tests.values()))
head = json.dumps({'argv': [sys.executable] + sys.argv, 'sys_path_prefix': PATHS, 'TMPDIR': os.environ['TMPDIR'],
                   'module_counts': {m: len(ts) for m, ts in groups.items()}, 'unique_count': len(tests),
                   'ran': r.testsRun, 'failures': len(r.failures), 'errors': len(r.errors), 'ok': r.wasSuccessful()})
(HERE / f'HOLD_EXECUTION_TESTS_{tag}.txt').write_text(head + '\n' + buf.getvalue(), encoding='utf-8')
print(head)
print(buf.getvalue()[-6000:])
sys.exit(not r.wasSuccessful())
