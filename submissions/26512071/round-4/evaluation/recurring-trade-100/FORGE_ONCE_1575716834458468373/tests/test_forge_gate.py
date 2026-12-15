"""forge_gate on the REAL installed SDK (market_runtime + forge_utf8 + agent_kit, actual RecurringSigner, SDK spies).
TEST gate configs only; the live counter (TASK/gate_state/live) must stay untouched."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_fixture as gf  # noqa: E402
from gate_fixture import kit, forge_gate, ALLOWED  # noqa: E402

T = gf.T
LIVE_STATE_BEFORE = forge_gate.LIVE.state.exists()


def tmpdirs():
    (T / 'tmp').mkdir(exist_ok=True)
    base = Path(tempfile.mkdtemp(dir=T / 'tmp', prefix='gate-'))
    (base / 'root').mkdir()
    return base / 'root', base / 'g'


def denied(tmp):
    d = Path(tmp) / 'state' / 'denied'
    return [json.loads(p.read_text()) for p in sorted(d.glob('*.json'))] if d.is_dir() else []


class Base(unittest.TestCase):
    def setUp(self):
        self.root, self.tmp = tmpdirs()
        self.tmp.mkdir()
        self.addCleanup(shutil.rmtree, self.root.parent, True)


class MultiProcess(Base):
    def spawn(self, n, mode='forge', name=ALLOWED):
        start = self.tmp / 'go'
        procs, outs = [], []
        for i in range(n):
            o = self.tmp / ('out%d.json' % i)
            outs.append(o)
            procs.append(subprocess.Popen([sys.executable, '-s', str(T / 'tests/gate_proc.py'), mode, str(self.root),
                                           str(self.tmp), str(start), str(o), name], cwd=str(T)))
        time.sleep(4.0)                                     # all imported and waiting at the barrier
        start.write_text('go')
        rcs = [p.wait(180) for p in procs]
        return rcs, [json.loads(o.read_text()) if o.exists() else None for o in outs]

    def test_hardcap_exactly_one_original_across_os_processes(self):
        rcs, outs = self.spawn(6)
        spy = gf.lines(self.tmp / 'spy_original_forge.jsonl')
        self.assertEqual(rcs, [0] * 6)
        self.assertEqual(len(spy), 1, spy)                  # exactly ONE call of the original SDK forge
        passed = [o for o in outs if isinstance(o['out'], dict) and o['out'].get('test') == 'passed']
        refused = [o for o in outs if isinstance(o['out'], str) and 'already admitted' in o['out']]
        self.assertEqual((len(passed), len(refused)), (1, 5), outs)
        self.assertEqual(passed[0]['out']['tool'], ALLOWED)
        ev = denied(self.tmp)
        self.assertEqual(len(ev), 5)
        self.assertTrue(all(e['reason'] == 'cap_exhausted_one_forge_total' for e in ev))
        st = json.loads((self.tmp / 'state/admission.json').read_text())
        self.assertEqual(st['pid'], spy[0]['pid'])
        self.assertTrue((self.tmp / 'state/completion.json').exists())
        # durable after restart: a new process is refused before the original
        rcs2, outs2 = self.spawn(1)
        self.assertEqual(len(gf.lines(self.tmp / 'spy_original_forge.jsonl')), 1)
        self.assertIn('already admitted', outs2[0]['out'])
        self.assertEqual(outs2[0]['status']['state'], 'COMPLETED')

    def test_crash_inside_original_is_conservative(self):
        rcs, outs = self.spawn(1, mode='crash')
        self.assertEqual(rcs, [9])
        self.assertEqual(len(gf.lines(self.tmp / 'spy_original_forge.jsonl')), 1)
        self.assertTrue((self.tmp / 'state/admission.json').exists())
        self.assertFalse((self.tmp / 'state/completion.json').exists())
        rcs2, outs2 = self.spawn(2)                         # restart after crash: cap stays consumed
        self.assertEqual(rcs2, [0, 0])
        self.assertEqual(len(gf.lines(self.tmp / 'spy_original_forge.jsonl')), 1)
        self.assertTrue(all('already admitted' in o['out'] for o in outs2))
        self.assertEqual(outs2[0]['status']['state'], 'ADMITTED_UNRESOLVED')
        self.assertFalse((self.root / 'tools' / ALLOWED).exists())

    def test_nonallowed_names_in_processes_never_reach_original(self):
        rcs, outs = self.spawn(3, name='forum_engagement')
        self.assertEqual(rcs, [0, 0, 0])
        self.assertEqual(gf.lines(self.tmp / 'spy_original_forge.jsonl'), [])
        self.assertFalse((self.tmp / 'state/admission.json').exists())
        self.assertEqual([e['reason'] for e in denied(self.tmp)], ['name_not_allowed_in_gated_generation'] * 3)


class InProcess(Base):
    def test_nonallowed_and_malformed_denied_before_original_and_do_not_consume(self):
        with gf.Installed(self.root, self.tmp) as fx:
            cases = [gf.forge_args('safe_restock_100'), gf.forge_args('forum_engagement'), gf.forge_args(''),
                     {'name': None}, 'not-a-dict-is-not-reachable' and {},
                     gf.forge_args(permission=dict(gf.PERM, pay_limit=100001)),
                     gf.forge_args(permission=dict(gf.PERM, identity=['shop', 'buyer'])),
                     gf.forge_args(permission=dict(gf.PERM, write=['restock_records', 'x'])),
                     gf.forge_args(permission=None)]
            for a in cases:
                out = fx.toolbox.forge(a)
                self.assertIsInstance(out, str)
                self.assertTrue(out.startswith('error: forge_gate'), out)
            self.assertEqual(gf.lines(fx.spy_forge), [])
            self.assertEqual(gf.lines(fx.spy_run), [])          # no runner subprocess either
            self.assertEqual(len(denied(self.tmp)), len(cases))
            self.assertEqual(fx.gate.status()['state'], 'OPEN')
            out = fx.toolbox.forge(gf.forge_args())             # the one allowed forge still admitted
            self.assertEqual(out['test'], 'passed', out)
            self.assertEqual(len(gf.lines(fx.spy_forge)), 1)
            self.assertIn('already admitted', fx.toolbox.forge(gf.forge_args()))
            self.assertEqual(len(gf.lines(fx.spy_forge)), 1)

    def test_concurrent_threads_one_original(self):
        with gf.Installed(self.root, self.tmp) as fx:
            outs, barrier = [], threading.Barrier(8)

            def go():
                barrier.wait()
                outs.append(fx.toolbox.forge(gf.forge_args()))
            ts = [threading.Thread(target=go) for _ in range(8)]
            [t.start() for t in ts]
            [t.join(120) for t in ts]
            self.assertEqual(len(gf.lines(fx.spy_forge)), 1)
            self.assertEqual(sum(1 for o in outs if isinstance(o, dict) and o.get('test') == 'passed'), 1)
            self.assertEqual(len(denied(self.tmp)), 7)

    def test_selftest_runs_in_existing_sdk_test_scope(self):
        with gf.Installed(self.root, self.tmp) as fx:
            out = fx.toolbox.forge(gf.forge_args())
            self.assertEqual(out['test'], 'passed', out)
            grants = [g for g in gf.lines(fx.spy_grant) if g['tool'] == ALLOWED]
            self.assertEqual(len(grants), 1)
            self.assertEqual((grants[0]['scope'], grants[0]['cap']), (True, True))   # TestIsolatedToolbox scope
            self.assertFalse(fx.signer._test_scope.enabled)
            self.assertEqual(fx.signer.caps, {})                                       # revoked by SDK run
            self.assertFalse(fx.gate.forging())

    def test_run_blocked_before_grant_including_cached_routes(self):
        with gf.Installed(self.root, self.tmp) as fx:
            self.assertEqual(fx.toolbox.forge(gf.forge_args())['test'], 'passed')
            base_grants, base_runs = len(gf.lines(fx.spy_grant)), len(gf.lines(fx.spy_run))
            tb = fx.toolbox
            self.assertIn(ALLOWED, tb.tools)                       # cached tool entry exists
            outs = [tb.call(ALLOWED, {'x': 1}), tb.run(ALLOWED, 'call', {'x': 1}),
                    tb.run('other_name', 'call', {}, d=tb.dir / ALLOWED), tb.run(ALLOWED, 'test', {}),
                    fx.new_toolbox().call(ALLOWED, {'x': 1})]      # restart-style reload from disk
            for o in outs:
                self.assertFalse(o['ok'])
                self.assertIn('forge_gate', o['error'])
            # alternate cached class routes skipping GatedToolbox.run: second layer refuses at grant
            for route in (fx.desk.run, gf.SDK_TOOLBOX.run):
                with self.assertRaises(PermissionError):
                    route(tb, ALLOWED, 'call', {'x': 1})
            with self.assertRaises(PermissionError):
                fx.signer.grant(ALLOWED, gf.PERM, 30)
            self.assertEqual(len(gf.lines(fx.spy_grant)), base_grants)     # zero SDK grants
            self.assertEqual(len(gf.lines(fx.spy_run)), base_runs)         # zero runner subprocesses
            self.assertEqual(fx.signer.caps, {})
            reasons = {e['reason'] for e in denied(self.tmp)}
            self.assertTrue({'run_blocked_parent_pin_required', 'test_mode_outside_admitted_forge',
                             'grant_outside_gated_path'} <= reasons, reasons)

    def test_parent_pin_is_the_only_unlock_and_must_be_exact(self):
        with gf.Installed(self.root, self.tmp) as fx:
            self.assertEqual(fx.toolbox.forge(gf.forge_args())['test'], 'passed')
            logic = forge_gate.sha_file(fx.toolbox.dir / ALLOWED / 'logic.py')
            acc = fx.gate.cfg.run_acceptance
            for bad in ({'accepted': True, 'tool': ALLOWED, 'marker': forge_gate.MARKER, 'logic_sha256': '0' * 64},
                        {'accepted': False, 'tool': ALLOWED, 'marker': forge_gate.MARKER, 'logic_sha256': logic},
                        {'accepted': True, 'tool': 'x', 'marker': forge_gate.MARKER, 'logic_sha256': logic}):
                acc.write_text(json.dumps(bad))
                self.assertIn('forge_gate', fx.toolbox.call(ALLOWED, {})['error'])
            self.assertEqual([g for g in gf.lines(fx.spy_grant) if g['scope'] is False], [])
            acc.write_text(json.dumps({'accepted': True, 'tool': ALLOWED, 'marker': forge_gate.MARKER, 'logic_sha256': logic}))
            out = fx.toolbox.call(ALLOWED, {'x': 7})
            self.assertEqual(out.get('result'), {'ok': True, 'testing': False, 'echo': 7}, out)
            g = [g for g in gf.lines(fx.spy_grant) if g['scope'] is False]
            self.assertEqual([(x['tool'], x['cap']) for x in g], [(ALLOWED, True)])
            self.assertEqual(fx.signer.caps, {})


class Delegation(Base):
    def setUp(self):
        super().setUp()
        d = self.root / 'tools' / 'echo_tool'                      # pre-existing on-disk tool loaded by SDK load()
        d.mkdir(parents=True)
        (d / 'permission.yml').write_text(kit.write_permission('echo_tool', 'echo', {'timeout': 30}, 1, None), encoding='utf-8')
        (d / 'logic.py').write_text(gf.LOGIC, encoding='utf-8')
        (d / 'test.py').write_text(gf.TEST, encoding='utf-8')
        (d / 'forge.json').write_text(json.dumps({'sha256': {f: kit.sha(d / f) for f in ('permission.yml', 'logic.py', 'test.py')}}))

    def observe(self, gated):
        import customer_desk
        tmp = self.tmp / ('g%d' % gated)
        tmp.mkdir()
        root = self.root.parent / ('root%d' % gated)               # identical fresh copy per observation
        shutil.copytree(self.root, root)
        with gf.Installed(root, tmp, gated=gated) as fx:
            tb = fx.toolbox
            r = {'mro': [c.__qualname__ for c in type(tb).__mro__], 'tools': sorted(tb.tools),
                 'a2a': tb.handler('a2a'), 'listing': tb.listing(),
                 'retired': [tb.call(n, {}) for n in customer_desk.RETIRED],
                 'echo': tb.call('echo_tool', {'x': 3}), 'echo_test': tb.run('echo_tool', 'test', {}),
                 'read': tb.read('echo_tool'), 'grants': gf.lines(fx.spy_grant), 'runs': len(gf.lines(fx.spy_run)),
                 'has_ops_memory': hasattr(tb, 'ops_memory'), 'signer': type(fx.signer).__qualname__}
            r['echo'].pop('printed', None)
            r['echo_test'].pop('printed', None)
            return r

    def test_existing_delegation_unchanged(self):
        plain, gated = self.observe(False), self.observe(True)
        for r in (plain, gated):
            for g in r['grants']:
                g.pop('pid')
        self.assertEqual(gated['mro'][1:], plain['mro'])               # gated = exactly one subclass over the installed DeskToolbox
        self.assertEqual(plain['mro'][0], 'installed.<locals>.DeskToolbox')
        for k in ('tools', 'a2a', 'listing', 'retired', 'echo', 'echo_test', 'read', 'grants', 'runs',
                  'has_ops_memory', 'signer'):
            self.assertEqual(plain[k], gated[k], k)
        self.assertEqual(gated['echo']['result'], {'ok': True, 'testing': False, 'echo': 3})
        self.assertEqual(gated['a2a'], 'customer_desk')


class Config(unittest.TestCase):
    def test_live_config_fixed_and_untouched(self):
        with self.assertRaises(ValueError):
            forge_gate.test_config(forge_gate.LIVE.state)
        with self.assertRaises(ValueError):
            forge_gate.test_config(forge_gate.LIVE.state.parent)
        with self.assertRaises(AttributeError):
            forge_gate.LIVE.state = Path('x')
        with self.assertRaises(TypeError):
            forge_gate.Gate({'state': 'x'})
        self.assertEqual(forge_gate.LIVE.state, T / 'gate_state' / 'live')
        self.assertFalse(hasattr(forge_gate.Gate, 'reset'))
        self.assertEqual(forge_gate.LIVE.state.exists(), LIVE_STATE_BEFORE)


if __name__ == '__main__':
    unittest.main(verbosity=2)
