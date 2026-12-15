"""Offline tests for the one-forge forum gate. Disposable state only; never the live counter or other gates."""
import json, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forum_forge_gate as g


def args(**kw):
    a = {'name': g.ALLOWED, 'description': 'd', 'permission': dict(g.EXPECTED_PERMISSION),
         'logic': 'def run(args, kit):\n    return {}\n', 'test': 'def test(run, kit):\n    pass\n'}
    a.update(kw)
    return a


class Box:
    def __init__(self, d):
        self.dir = Path(d)


class Signer:
    def __init__(self):
        self.granted = []

    def grant(self, tool, perm, seconds):
        self.granted.append(tool); return 'cap'


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
        self.base = Path(self.tmp.name)
        self.gate = g.Gate(g.test_config(self.base))
        self.box = Box(self.base / 'tools')

    def tearDown(self):
        self.tmp.cleanup()

    def original(self, calls):
        def forge(a):
            calls.append(a['name'])
            d = self.box.dir / a['name']; d.mkdir(parents=True, exist_ok=True)
            (d / 'logic.py').write_text(a['logic'], encoding='utf-8')
            self.assertTrue(self.gate.forging())
            self.assertIsNone(self.gate.run_refusal(self.box, a['name'], 'test', self.box.dir / ('.new-' + a['name'])))
            return {'test': 'passed'}
        return forge

    def pin(self, logic=None, completion=None, **kw):
        c = completion or g.sha_file(self.gate.cfg.state / 'original' / 'completion.json')
        a = {'accepted': True, 'marker': g.MARKER, 'tool': g.ALLOWED, 'completion_sha256': c,
             'logic_sha256': logic or g.sha_file(self.box.dir / g.ALLOWED / 'logic.py')}
        a.update(kw)
        self.gate.cfg.run_acceptance.write_text(json.dumps(a), encoding='utf-8')

    def test_single_forge_then_exhausted_no_reset(self):
        calls = []
        self.assertEqual(self.gate.admit_forge(self.box, args(), self.original(calls)), {'test': 'passed'})
        self.assertEqual(self.gate.status()['slots'], {'original': 'COMPLETED'})
        out = self.gate.admit_forge(self.box, args(), self.original(calls))
        self.assertIn('already used', out); self.assertEqual(calls, [g.ALLOWED])
        self.assertFalse(hasattr(g.Gate, 'reset'))

    def test_wrong_name_or_permission_never_reaches_original(self):
        calls = []
        self.assertIn('only', self.gate.admit_forge(self.box, args(name='other_tool'), self.original(calls)))
        for perm in (dict(g.EXPECTED_PERMISSION, wallet=['pay']), dict(g.EXPECTED_PERMISSION, pay_limit=1),
                     dict(g.EXPECTED_PERMISSION, network=['market.ourolabs.ai', 'evil.example']),
                     dict(g.EXPECTED_PERMISSION, identity=['shop', 'buyer'])):
            self.assertIn('permission', self.gate.admit_forge(self.box, args(permission=perm), self.original(calls)))
        self.assertEqual(calls, []); self.assertEqual(self.gate.status()['slots'], {'original': 'OPEN'})
        self.assertGreaterEqual(self.gate.status()['denied_events'], 5)

    def test_crash_after_admission_consumes_slot(self):
        def boom(a):
            raise RuntimeError('x')
        with self.assertRaises(RuntimeError):
            self.gate.admit_forge(self.box, args(), boom)
        self.assertIn('already used', self.gate.admit_forge(self.box, args(), self.original([])))

    def test_run_blocked_until_exact_pin(self):
        self.gate.admit_forge(self.box, args(), self.original([]))
        self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))
        self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'test', None))   # test outside forge
        self.pin(logic='0' * 64); self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))
        self.pin(completion='f' * 64); self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))
        self.pin(marker='other'); self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))
        self.pin(); self.assertIsNone(self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))
        (self.box.dir / g.ALLOWED / 'logic.py').write_text('def run(a,k):\n return 1\n', encoding='utf-8')
        self.assertIn('error', self.gate.run_refusal(self.box, g.ALLOWED, 'call', None))   # drift after pin
        self.assertIsNone(self.gate.run_refusal(self.box, 'unrelated_tool', 'call', None))

    def test_signer_grant_only_on_gated_path_with_exact_permission(self):
        s = Signer(); self.gate.guard_signer(s)
        with self.assertRaises(PermissionError):
            s.grant(g.ALLOWED, g.EXPECTED_PERMISSION, 30)
        self.gate._tls.run_admitted = True
        try:
            with self.assertRaises(PermissionError):
                s.grant(g.ALLOWED, dict(g.EXPECTED_PERMISSION, wallet=['pay']), 30)
            self.assertEqual(s.grant(g.ALLOWED, g.EXPECTED_PERMISSION, 30), 'cap')
        finally:
            self.gate._tls.run_admitted = False
        self.assertEqual(s.grant('other', {}, 30), 'cap')

    def test_later_gate_replaces_not_stacks_on_signer(self):
        s = Signer(); self.gate.guard_signer(s)
        g2 = g.Gate(g.test_config(self.base / 'second')); g2.guard_signer(s)
        g2._tls.run_admitted = True
        try:
            self.assertEqual(s.grant(g.ALLOWED, g.EXPECTED_PERMISSION, 30), 'cap')   # old gate does not veto
        finally:
            g2._tls.run_admitted = False
        self.gate._tls.run_admitted = True
        try:
            with self.assertRaises(PermissionError):                                   # superseded gate grants nothing
                s.grant(g.ALLOWED, g.EXPECTED_PERMISSION, 30)
        finally:
            self.gate._tls.run_admitted = False

    def test_cross_process_single_admission(self):
        code = ('import sys\nsys.path.insert(0,%r)\nimport forum_forge_gate as g\nfrom pathlib import Path\n'
                'G=g.Gate(g.test_config(%r))\n'
                'class B:\n    dir=Path(%r)\n'
                'print(G.admit_forge(B(),{"name":g.ALLOWED,"permission":dict(g.EXPECTED_PERMISSION),"logic":"def run(a,k):pass","test":"def test(r,k):pass"},lambda a:"FORGED"))\n'
                ) % (str(HERE), str(self.base), str(self.base / 'tools'))
        outs, errs = [], []

        def one():
            p = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
            outs.append(p.stdout.strip()); errs.append(p.stderr[-300:])
        ths = [threading.Thread(target=one) for _ in range(4)]
        [t.start() for t in ths]; [t.join() for t in ths]
        self.assertEqual(sum(o == 'FORGED' for o in outs), 1, (outs, errs))
        self.assertEqual(sum('already' in o for o in outs), 3, outs)

    def test_never_aliases_live_or_exhausted_states(self):
        with self.assertRaises(ValueError):
            g.test_config(g.LIVE.state)
        with self.assertRaises(ValueError):
            g.GateConfig(HERE.parent / 'SCOPE_EXPANSION_1575830041672032368' / 'gate_state' / 'x', self.base / 'p', 'test')
        with self.assertRaises(ValueError):
            g.GateConfig(HERE.parent / 'FORGE_ONCE_1575716834458468373' / 'gate_state', self.base / 'p', 'test')
        self.assertFalse(g.LIVE.state.exists())


if __name__ == '__main__':
    unittest.main()
