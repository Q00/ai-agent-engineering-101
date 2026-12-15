"""SDK Toolbox.forge generation selftest through the real Source/Gated/Desk/TestIsolated/SDK chain.

Fixture isolation: tool root = temp dir, gate state = fixture-runs/selftest-<uuid> (scope_forge_gate.test_config),
fake identity keys/tokens, local SDK Signer on 127.0.0.1; live gate status compared before/after; maroo.pay and
in-process urlopen trip. Run:  python -m unittest selftest_fix/test_sdk_forge_selftest.py -v   (from the stage dir)
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import urllib.request
import uuid

STAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STAGE))
import scope_launch_candidate as L  # noqa: E402
import agent_kit as kit  # noqa: E402
import scope_forge_gate as fg  # noqa: E402

SDK_TOOLBOX, SDK_SIGNER = kit.Toolbox, kit.Signer
NAME = fg.ALLOWED
PERM = fg.EXPECTED_PERMISSION
ROLE = (PERM.get('identity') or ['buyer'])[0]
WALLET = set(PERM.get('wallet') or [])
PINS = {p: hashlib.sha256((L.ROOT / p).read_bytes()).hexdigest() for p in L.ALLOWLIST if (L.ROOT / p).is_file()}
assert NAME == 'scope_restock_100a'

LOGIC = "def run(args, kit):\n    return {'ok': True, 'harmless': True, 'echo': args.get('probe')}\n"
TEST = f'''
ROLE, WALLET = {ROLE!r}, {sorted(WALLET)!r}

def _refused(f):
    try:
        f()
    except Exception:
        return True
    return False

def test(run, kit):
    assert kit.testing is True, 'kit.testing must be the real SDK test flag'
    assert run({{'probe': 'sdk-native-positive'}}, kit) == {{'ok': True, 'harmless': True, 'echo': 'sdk-native-positive'}}
    if 'pay' in WALLET:
        assert kit.pay('0x' + '1' * 40, 1, role=ROLE) == '0x' + '0' * 64, 'pay must be the canonical SDK mock'
    else:
        assert _refused(lambda: kit.pay('0x' + '1' * 40, 1, role=ROLE))
    assert _refused(lambda: kit.sign({{'a': 1}}, ROLE)), 'sign must be blocked'
    assert _refused(lambda: kit.sign_jwt({{'a': 1}}, ROLE)), 'sign_jwt must be blocked'
'''
if 'sign' in WALLET or 'sign_jwt' in WALLET:
    raise SystemExit('EXPECTED_PERMISSION grants sign/sign_jwt; this selftest expects them blocked')


class FakeKey:
    def sign(self, *a):
        raise AssertionError('fake identity key must never sign')


class Base(unittest.TestCase):
    def setUp(self):
        import market_runtime
        import forge_utf8_runtime
        import os
        scratch = Path(os.environ['LOCALAPPDATA']) / 'hermes/cache/scratch'
        scratch.mkdir(parents=True, exist_ok=True)
        self._tmp = tempfile.TemporaryDirectory(prefix='sdk-forge-selftest-', dir=scratch)
        self.root = Path(self._tmp.name)
        (self.root / 'logs').mkdir()
        self.gstate = STAGE / 'fixture-runs' / ('selftest-' + uuid.uuid4().hex)
        self.gate = fg.Gate(fg.test_config(self.gstate))
        self.live_before = fg.Gate(fg.LIVE).status()
        self.trips = []
        trip = lambda tag: (lambda *a, **k: self.trips.append(tag) or (_ for _ in ()).throw(AssertionError(tag)))
        self.cms = [market_runtime.installed(kit, None), forge_utf8_runtime.installed(kit),
                    mock.patch.object(urllib.request, 'urlopen', trip('http')),
                    mock.patch.object(kit.maroo, 'pay', trip('maroo.pay'))]
        for c in self.cms:
            c.__enter__()
        self.desk = kit.Toolbox
        self.assertEqual(self.desk.__qualname__, 'installed.<locals>.DeskToolbox')
        self.signer = kit.Signer({ROLE: FakeKey()}, self.root)
        self.assertTrue(hasattr(self.signer, 'test_capabilities'), 'installed Signer must grant tagged test capability')
        self.ctx = {'market': 'https://market.invalid', 'name': 'selftest', 'addresses': {ROLE: '0x' + '2' * 40},
                    'tokens': {ROLE: 'fake-token'}, 'signer': self.signer}
        self.gated = fg.gated_toolbox(self.desk, self.gate)
        self.Cls = L.source_transport(self.gated, PINS)
        self.assertIs(self.Cls.__mro__[1], self.gated)
        self.assertIs(self.Cls.__mro__[2], self.desk)
        self.assertIn(SDK_TOOLBOX, self.Cls.__mro__)
        self.tb = self.Cls(self.root, self.ctx)
        self.entries = []
        real_run = SDK_TOOLBOX.run

        def rec(s, n, m, a=None, d=None):
            self.entries.append((n, m, a, None if d is None else Path(d).name))
            return real_run(s, n, m, a, d)
        self.cms.append(mock.patch.object(SDK_TOOLBOX, 'run', rec))
        self.cms[-1].__enter__()
        self.grants, self.operations, self.canonical_pay = [], [], []
        grant, do, sdk_do = self.signer.grant, self.signer.do, SDK_SIGNER.do

        def record_grant(*a, **kw):
            cap = grant(*a, **kw)
            self.grants.append(dict(tool=a[0], trusted_test=self.signer.caps[cap].get('trusted_test')))
            return cap

        def record_do(req):
            self.operations.append(dict(op=req.get('op'), trusted_test=self.signer.caps.get(req.get('cap'), {}).get('trusted_test')))
            return do(req)

        def record_sdk_do(signer, req):
            result = sdk_do(signer, req)
            if req.get('op') == 'pay':
                self.canonical_pay.append(dict(testing=req.get('testing'), result=result))
            return result

        self.signer.grant, self.signer.do = record_grant, record_do
        self.cms.append(mock.patch.object(SDK_SIGNER, 'do', record_sdk_do))
        self.cms[-1].__enter__()

    def tearDown(self):
        for c in reversed(self.cms):
            c.__exit__(None, None, None)
        self.signer.http.shutdown()
        self._tmp.cleanup()
        shutil.rmtree(self.gstate, ignore_errors=True)
        self.assertIs(kit.Toolbox, SDK_TOOLBOX)
        self.assertEqual(fg.Gate(fg.LIVE).status(), self.live_before)
        self.assertEqual(self.trips, [])
        self.assertEqual(self.signer.caps, {})

    def forge_args(self, **over):
        return dict(dict(name=NAME, description='harmless selftest fixture', permission=PERM, logic=LOGIC, test=TEST),
                    **over)

    def fake_new_dir(self, base):
        d = Path(base) / ('.new-' + NAME)
        d.mkdir(parents=True, exist_ok=True)
        (d / 'permission.yml').write_text(kit.write_permission(NAME, 'x', PERM, 1, None), encoding='utf-8')
        (d / 'logic.py').write_text(LOGIC, encoding='utf-8')
        (d / 'test.py').write_text(TEST, encoding='utf-8')
        return d


class ForgeSelftest(Base):
    def test_actual_forge_runs_sdk_selftest_with_args_none(self):
        out = self.tb.forge(self.forge_args())
        self.assertNotIsInstance(out, str, out)
        self.assertNotEqual(out.get('test'), 'failed', out)
        self.assertEqual(self.entries, [(NAME, 'test', None, '.new-' + NAME)])
        self.assertTrue((self.root / 'tools' / NAME / 'logic.py').is_file())
        self.assertEqual(self.gate.status()['slots']['original'], 'COMPLETED')
        self.assertEqual(self.signer.caps, {})
        self.assertEqual(self.grants, [{'tool': NAME, 'trusted_test': True}])
        self.assertEqual(self.canonical_pay, [{'testing': True, 'result': '0x' + '0' * 64}])
        self.assertEqual([x['op'] for x in self.operations], ['pay', 'sign', 'sign_jwt'])
        self.assertTrue(all(x['trusted_test'] is True for x in self.operations))
        import sqlite3
        intent_rows = 0
        financial_files = []
        for p in self.root.rglob('*'):
            if p.is_file() and p.read_bytes()[:16] == b'SQLite format 3\x00':
                from contextlib import closing
                with closing(sqlite3.connect(p)) as con:
                    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                        if table == 'intents':
                            intent_rows += con.execute('SELECT COUNT(*) FROM intents').fetchone()[0]
                financial_files.append(str(p.relative_to(self.root)))
        self.assertEqual(intent_rows, 0)
        proof = dict(native_dummy_positive=True, business_procurement_positive=False,
                     real_sdk_forge=True, real_forge_runner=True, sdk_run_args_none=True,
                     mro=[c.__qualname__ for c in self.Cls.__mro__], grants=self.grants,
                     operations=self.operations, canonical_pay=self.canonical_pay,
                     financial_intent_rows=intent_rows, fixture_sqlite_files=financial_files,
                     live_gate_unchanged=fg.Gate(fg.LIVE).status() == self.live_before,
                     installed_logic_sha256=hashlib.sha256((self.root / 'tools' / NAME / 'logic.py').read_bytes()).hexdigest())
        (STAGE / 'selftest_fix' / 'NATIVE_POSITIVE_PROOF.json').write_text(json.dumps(proof, indent=2))


class Negatives(Base):
    def assertRejected(self, out):
        self.assertIs(out.get('ok'), False, out)
        self.assertEqual(self.entries, [])

    def test_ordinary_same_name_args_none_rejected(self):
        before = self.gate.status()
        for mode in ('call', 'execute'):
            self.assertRejected(self.tb.run(NAME, mode))
            self.assertRejected(self.desk.run(self.tb, NAME, mode, None, None))
        self.assertRejected(self.tb.call(NAME, None))
        after = self.gate.status()
        self.assertEqual(after['slots'], before['slots'])
        self.assertEqual(after['denied_events'], before['denied_events'] + 3)

    def test_caller_flags_and_spoofed_test_mode_rejected(self):
        spoof = self.fake_new_dir(self.root / 'tools')
        elsewhere = self.fake_new_dir(self.root / 'elsewhere')
        for args in ({'testing': True}, {'official': True}, {'testing': True, 'official': True}):
            self.assertRejected(self.desk.run(self.tb, NAME, 'test', args, spoof))
        # outside an admitted forge: exact SDK shape still owned-precheck rejected
        self.assertRejected(self.tb.run(NAME, 'test', None, spoof))
        self.assertRejected(self.desk.run(self.tb, NAME, 'test', None, spoof))
        # forged thread flag without the gate lock / with wrong path / wrong mode
        self.gate._tls.forging = True
        try:
            self.assertRejected(self.desk.run(self.tb, NAME, 'test', None, spoof))
            with self.gate._lock:
                for m, d in (('test', elsewhere), ('test', str(spoof) + '/../x'), ('TEST', spoof), ('call', spoof),
                             ('test', None)):
                    self.assertRejected(self.desk.run(self.tb, NAME, m, None, d))
                # a different (unbound) gate on the signer is not the trusted gate
                other = fg.Gate(fg.test_config(self.gstate / 'other'))
                other._tls.forging = True
                with other._lock, mock.patch.object(self.signer, '_scope_forge_gate', other):
                    self.assertRejected(self.desk.run(self.tb, NAME, 'test', None, spoof))
        finally:
            self.gate._tls.forging = False
        self.assertFalse((self.gstate / 'original' / 'admission.json').exists())

    def test_source_reader_gets_no_selftest_grade(self):
        spoof = self.fake_new_dir(self.root / 'tools')
        self.gate._tls.forging = True
        try:
            with self.gate._lock:
                self.assertFalse(self.tb._trusted_forge_selftest(L.TOOL, 'test', None, spoof))
                self.assertFalse(self.tb._trusted_forge_selftest('scope_snapshot_read', 'test', None, spoof))
        finally:
            self.gate._tls.forging = False
        self.assertEqual(self.entries, [])


if __name__ == '__main__':
    unittest.main()
