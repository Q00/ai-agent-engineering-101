"""Parent fixture adapter for the OFFICIAL market-generated demand_quote_guard_100 (run only AFTER the one forge).

  ROOT\\.venv\\Scripts\\python.exe -s TASK\\tests\\test_official_wrapper.py --receipt TASK\\logs\\OFFICIAL_FORGE_RECEIPT.json
receipt (parent-written from the forge reply / installed dir): {"tool": "demand_quote_guard_100", "logic_sha256": ..,
"permission_sha256": .., "test_sha256": ..}. Reads ROOT/tools/demand_quote_guard_100/{logic.py,permission.yml,test.py}
and requires actual sha == receipt. No installed logic -> exit 3 OFFICIAL_WRAPPER_NOT_FORGED; no/mismatched receipt ->
exit 4; logic equal to the human seam template -> exit 5 (never official positivity). Otherwise the exact official
bytes (+ official permission.yml/test.py) replace the seam HARNESS in each disposable fixture root of test_quote_guard
and the SAME real chain runs (Loader + Worker: single quote positive + replay, negatives, tampered helper, pins).
The helper is the pinned candidate conditional_restock.py; if ROOT/conditional_restock.py exists it must be that exact
helper. Seam-only checks (CRLF literal anchor mutation, Constants) are NOT inherited.
  --seam-selftest : adapter mechanics only, using the seam template as stand-in; labelled SEAM_SELFTEST_NOT_OFFICIAL.
"""
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
T = HERE.parent
ROOT = T.parents[2]
TOOL = ROOT / 'tools/demand_quote_guard_100'
PERMISSION = {'network': r'\[market\.ourolabs\.ai\]', 'write': r'\[restock_records\]', 'identity': r'\[shop\]',
              'wallet': r'\[pay\]', 'pay_limit': '100000', 'timeout': '120'}
args = sys.argv[1:]
sys.argv = sys.argv[:1]
SELFTEST = '--seam-selftest' in args
sys.path.insert(0, str(HERE))


def h(b):
    return hashlib.sha256(b).hexdigest()


def die(code, state, **kw):
    print(json.dumps(dict(state=state, **kw)), flush=True)
    sys.exit(code)


if not SELFTEST:
    if not (TOOL / 'logic.py').is_file():
        die(3, 'OFFICIAL_WRAPPER_NOT_FORGED', expected=str(TOOL / 'logic.py'))
    try:
        receipt = json.loads(Path(args[args.index('--receipt') + 1]).read_text(encoding='utf-8'))
    except (ValueError, IndexError, OSError) as e:
        die(4, 'OFFICIAL_RECEIPT_MISSING', error=type(e).__name__)
    files = {k: (TOOL / n).read_bytes() if (TOOL / n).is_file() else None
             for k, n in (('logic', 'logic.py'), ('permission', 'permission.yml'), ('test', 'test.py'))}
    actual = {k + '_sha256': v and h(v) for k, v in files.items()}
    if receipt.get('tool') != 'demand_quote_guard_100' or any(receipt.get(k) != v or v is None for k, v in actual.items()):
        die(4, 'OFFICIAL_RECEIPT_MISMATCH', actual=actual, receipt=receipt)

import test_quote_guard as tq  # noqa: E402

if SELFTEST:
    files = {'logic': tq.HARNESS.encode('utf-8'),
             'permission': (tq.V8 / 'permission.yml').read_bytes().replace(b'name: safe_restock_100',
                                                                          b'name: demand_quote_guard_100'),
             'test': b"def test(run,kit):\n    assert run({},kit)['state']=='TEST_ONLY'\n"}
GEN_BYTES = files['logic']
GEN = GEN_BYTES.decode('utf-8')
GEN_SHA = h(GEN_BYTES)
IS_SEAM = GEN == tq.HARNESS
if IS_SEAM and not SELFTEST:
    die(5, 'INSTALLED_LOGIC_IS_HUMAN_SEAM_TEMPLATE_NOT_OFFICIAL', sha256=GEN_SHA)
root_helper = ROOT / 'conditional_restock.py'
if root_helper.is_file() and h(root_helper.read_bytes()) != tq.HELPER_SHA:
    die(6, 'ROOT_HELPER_NOT_PINNED_CANDIDATE', root=h(root_helper.read_bytes()), pinned=tq.HELPER_SHA)

tq.HARNESS, tq.HARNESS_SHA = GEN, GEN_SHA          # activation() / Worker.setUp read these module globals
_mkroot = tq.mkroot


def official_mkroot(harness=GEN):
    d = _mkroot(harness)
    td = d / 'tools' / tq.cr.NEW_TOOL
    (td / 'permission.yml').write_bytes(files['permission'])     # official permission/test bytes, not the seam's
    (td / 'test.py').write_bytes(files['test'])
    return d


tq.mkroot = official_mkroot
print('SEAM_SELFTEST_NOT_OFFICIAL' if SELFTEST else 'OFFICIAL_LOGIC',
      json.dumps({'logic_sha256': GEN_SHA, 'helper_sha256': tq.HELPER_SHA, 'is_seam_template': IS_SEAM}), flush=True)


class Static(unittest.TestCase):
    def test_pins_permission_and_test_bytes(self):
        self.assertEqual(GEN.count(tq.HELPER_SHA), 1)
        self.assertEqual(GEN.count('bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'), 1)
        perm = files['permission'].decode('utf-8')
        self.assertIn('name: demand_quote_guard_100', perm)
        for k, v in PERMISSION.items():
            self.assertRegex(perm, r'(?m)^\s+%s:\s*%s\s*$' % (k, v))
        self.assertIn('TEST_ONLY', files['test'].decode('utf-8'))

    def test_testing_early_return_before_file_or_network(self):
        def no_net(name):
            raise AssertionError('network touched in testing: ' + name)
        boom = types.ModuleType('httpx')
        boom.__getattr__ = no_net
        root = official_mkroot()
        self.addCleanup(tq.shutil.rmtree, root, True)
        before = sorted(root.rglob('*'))
        saved = sys.modules.get('httpx')
        sys.modules['httpx'] = boom
        try:
            ns = {'__name__': 'official_logic', '__file__': str(root / 'tools' / tq.cr.NEW_TOOL / 'logic.py')}
            exec(compile(GEN, 'official_logic', 'exec'), ns)
            out = ns['run']({}, types.SimpleNamespace(testing=True, root=str(root)))
        finally:
            sys.modules.pop('httpx')
            if saved is not None:
                sys.modules['httpx'] = saved
        self.assertEqual(out.get('state'), 'TEST_ONLY')
        self.assertEqual(sorted(root.rglob('*')), before)


class OfficialWorker(tq.Worker):
    def test_malformed_pins_hold_before_network(self):
        """Pin mutations valid for any correct wrapper text (helper + archive sha); the seam-specific CRLF literal
        anchor mutation is not inherited."""
        wl = self.root / 'tools' / tq.cr.NEW_TOOL / 'logic.py'
        for name, text, want in [('helper_pin', GEN.replace(tq.HELPER_SHA, '0' * 64), 'helper_hash_mismatch'),
                                 ('archive_pin', GEN.replace('bcb86da03c', '0000000000'), 'archive_hash_mismatch')]:
            with self.subTest(name):
                self.assertNotEqual(text, GEN)
                wl.write_text(text, encoding='utf-8')
                self.new_lease()
                (self.root / tq.rt.LEASE_USED).write_text('')
                (self.root / tq.cr.PREINTENT_DIR).mkdir(exist_ok=True)
                out = self.base_call(tq.cr.NEW_TOOL, {'sku': tq.B, 'qty': 1, 'execute': True})
                self.assertEqual(out['result'].get('state'), 'HOLD', out)
                self.assertEqual(out['result'].get('reason'), want)
                self.assertEqual(self.mk()['log'], [])
                self.assertEqual(len(self.rpc.raws), 0)


def load():
    s = unittest.TestSuite()
    for cls in (Static, tq.Loader, OfficialWorker):
        s.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    return s


if __name__ == '__main__':
    r = unittest.TextTestRunner(verbosity=2).run(load())
    sys.exit(0 if r.wasSuccessful() else 1)
