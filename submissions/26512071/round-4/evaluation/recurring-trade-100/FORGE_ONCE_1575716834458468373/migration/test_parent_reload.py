"""Offline tests: signer-construction ordering (real candidate __new__) + parent_reload bridge with injected OS deps.
No process is killed or started, no live file is written (root is a temp dir; mig.check/apply/status are stubbed).
The simulated marker here proves only the bridge's readback logic; it is not proof of any real actor."""
import importlib.util
import inspect
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parent_reload as pr  # noqa: E402
import migrate_activation as mig  # noqa: E402

CAND = HERE.parent / 'candidate' / 'recurring_trade_runtime.py'


def load_candidate():
    sys.modules.setdefault('recurring_trade_guard', types.ModuleType('recurring_trade_guard'))
    spec = importlib.util.spec_from_file_location('cand_rtr_%d' % id(object()), CAND)
    m = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'recurring_trade_guard': mock.MagicMock()}):
        spec.loader.exec_module(m)
    return m


ACT = {'executor_logic_sha256': ['a' * 64], 'conditional_logic_sha256': ['c' * 64], 'init_id': 'i'}


class SignerOrdering(unittest.TestCase):
    """Proves why reload-before-activation is wrong and STOP->activation->ONE start is right."""

    def setUp(self):
        self.m = load_candidate()
        self.factory = next(f for _, f in inspect.getmembers(self.m, inspect.isfunction)
                            if 'class RecurringSigner' in inspect.getsource(f))
        self.act = {'v': None}
        self.m.load_activation = lambda root: self.act['v']
        self.m.base_signer_class = lambda root, g, o: object
        self.m.rg = mock.MagicMock()
        self.m.rg.recurring_signer.return_value = lambda keys, root: 'RECURRING'
        self.cr_calls = []
        self.cr = types.ModuleType('conditional_restock')

        def conditional_signer(base, official, logic, us):     # delegates to base: real __new__ output == base output
            self.cr_calls.append(logic)
            return base
        self.cr.conditional_signer = conditional_signer
        self.dp = types.ModuleType('demand_pilot')
        self.dp.signer = lambda g, o: (lambda keys, root: 'FALLBACK')
        self.patch = mock.patch.dict(sys.modules, {'demand_pilot': self.dp, 'conditional_restock': self.cr})
        self.patch.start()
        n = len(inspect.signature(self.factory).parameters)
        self.cls = self.factory(*([object] * n))

    def tearDown(self):
        self.patch.stop()

    def start_actor(self):          # an actor constructs its signer once at start and caches it
        return self.cls('keys', 'root')

    def test_before_activation_constructs_fallback(self):
        self.assertEqual(self.start_actor(), 'FALLBACK')

    def test_after_activation_constructs_recurring(self):
        self.act['v'] = ACT
        self.assertEqual(self.start_actor(), 'RECURRING')
        self.assertEqual(self.cr_calls, [frozenset(ACT['conditional_logic_sha256'])])   # conditional route bound

    def test_wrong_order_reload_then_activation_keeps_fallback(self):
        cached = self.start_actor()                       # reload BEFORE migration
        self.act['v'] = ACT                               # migration afterwards
        self.assertEqual(cached, 'FALLBACK')              # the running actor never re-selects

    def test_correct_order_stop_activation_one_start(self):
        self.act['v'] = ACT
        self.assertEqual(self.start_actor(), 'RECURRING')


PY = r'C:\Users\x\AppData\Local\Programs\Python\Python312\python.exe'
REL_CMD = PY + r' -s -u evaluation\recurring-trade-100\FORGE_ONCE_1575716834458468373\launch_gated.py --run'
NOW = 1795800000.0
TUN = {'pid': pr.TUNNEL_PID, 'birth': 100.0, 'cmdline': 'cloudflared tunnel run'}


VENV_CMD = r'C:\r\.venv\Scripts\python.exe -s -u evaluation\recurring-trade-100\FORGE_ONCE_1575716834458468373\launch_gated.py --run'


def procs(actor=True, worker=False, tunnel=True, actor_birth=pr.ACTOR_BIRTH, cmd=REL_CMD, new=None, redirector=None):
    p = {1: {'pid': 1, 'ppid': 0, 'birth': 1.0, 'cmd': 'cmd.exe /c run_gated.cmd'}}
    if actor:
        p[pr.ACTOR_PID] = {'pid': pr.ACTOR_PID, 'ppid': 1, 'birth': actor_birth, 'cmd': cmd}
        p[500] = {'pid': 500, 'ppid': pr.ACTOR_PID, 'birth': actor_birth + 1, 'cmd': 'conhost'}
    if tunnel:
        p[pr.TUNNEL_PID] = {'pid': pr.TUNNEL_PID, 'ppid': 7, 'birth': 100.0, 'cmd': TUN['cmdline']}
    if new is not None:
        p[4242] = {'pid': 4242, 'ppid': 3, 'birth': NOW + 0.5, 'cmd': 'cmd.exe /c run_gated.cmd'}
        p[7777] = dict({'pid': 7777, 'ppid': 4242, 'birth': NOW + 1, 'cmd': REL_CMD}, **new)
    if redirector is not None:          # cmd.exe 4242 -> .venv redirector 5000 -> actor 7777
        p[5000] = dict({'pid': 5000, 'ppid': 4242, 'birth': NOW + 0.7, 'cmd': VENV_CMD}, **redirector)
        p[7777]['ppid'] = 5000
    if worker:
        p[900] = {'pid': 900, 'ppid': 1, 'birth': 5.0, 'cmd': 'python forge_runner.py'}
    return p


def good_marker(**kw):
    return dict({'marker': mig.MARKER, 'at': NOW + 2, 'pid': 7777, 'checks': {k: True for k in pr.MARKER_CHECKS},
                 'signer_class': 'signer.<locals>.RecurringSigner'}, **kw)


class FakeDeps:
    def __init__(self, seq=None, gate=None, unres=None, post=None, marker=None):
        self.seq = list(seq or [procs(), procs(), procs(), procs(actor=False)])
        self.post = post or procs(actor=False, new={})          # snapshot after the ONE start
        self.mk = marker if marker is not None else good_marker()
        self.gate = gate or {'state': 'COMPLETED', 'cap': 1}
        self.unres = unres or {'unresolved': []}
        self.kills, self.starts = [], []

    def processes(self):
        if self.starts:
            return self.post
        return self.seq.pop(0) if len(self.seq) > 1 else self.seq[0]

    def unresolved(self):
        return self.unres

    def gate_status(self):
        return self.gate

    def kill(self, pid):
        self.kills.append(pid)
        return 0

    def start(self, root):
        self.starts.append(str(root))
        return 4242

    def sleep(self, s):
        pass

    def marker(self, root):
        return self.mk if self.starts else good_marker(pid=pr.ACTOR_PID, at=pr.ACTOR_BIRTH + 1)

    def now(self):
        return NOW


class Bridge(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='rl-')).resolve()
        (self.root / Path(pr.TUNNEL_REL).parent).mkdir(parents=True)
        (self.root / pr.TUNNEL_REL).write_text(json.dumps(TUN), encoding='utf-8')
        (self.root / pr.GATE_LIVE_REL).mkdir(parents=True)
        for r in pr.SOURCES:
            (self.root / r).parent.mkdir(parents=True, exist_ok=True)
            (self.root / r).write_bytes(b'src ' + r.encode())
        self.mrep = {'already_migrated': False, 'blockers': [], 'binding_sha256': 'b' * 64,
                     'planned_activation_sha256': 'p' * 64,
                     'binding': {'previous_activation_sha256': 'f' * 64, 'init_id': '220c'}}
        self.mig_ap = self.root / 'mig_ap.json'
        self.mig_ap.write_text(json.dumps(mig.approval_obj(self.mrep, True)), encoding='utf-8')
        self.order = []
        self.status = {'already_migrated': True, 'probe': {'loader_ok': True, 'activated': True}, 'run_pin': {'present': False}}
        ps = [mock.patch.object(mig, 'check', side_effect=lambda root, **k: self.mrep),
              mock.patch.object(mig, 'init_id_of', return_value='220c'),
              mock.patch.object(mig, 'ledger_view', return_value={'unresolved': []}),
              mock.patch.object(mig, 'apply', side_effect=self._mapply),
              mock.patch.object(mig, 'status', side_effect=lambda root: self.status)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.root, True)

    def _mapply(self, root, ap, attest_no_live_actor=False):
        self.order.append(('migrate', attest_no_live_actor, list(self.deps.kills), list(self.deps.starts)))
        return self.mrc, {'ok': self.mrc == 0}

    def approve(self, deps):
        rep = pr.drycheck(self.root, deps)
        ap = self.root / 'ap.json'
        ap.write_text(json.dumps(pr.approval_obj(rep)), encoding='utf-8')
        return rep, ap

    def run_apply(self, deps, mrc=0):
        self.deps, self.mrc = deps, mrc
        rep, ap = self.approve(deps)
        return pr.apply(self.root, ap, self.mig_ap, deps)

    def test_drycheck_clean(self):
        rep = pr.drycheck(self.root, FakeDeps())
        self.assertEqual(rep['blockers'], [])
        self.assertEqual(sorted(t['pid'] for t in rep['owned_tree']), [500, pr.ACTOR_PID])

    def test_drycheck_blockers(self):
        cases = [(FakeDeps([procs(actor_birth=1.0)]), 'actor_identity_mismatch'),
                 (FakeDeps([procs(tunnel=False)]), 'tunnel_identity_mismatch'),
                 (FakeDeps([procs(worker=True)]), 'active_workers'),
                 (FakeDeps(unres={'unresolved': ['x']}), 'unresolved_ledger'),
                 (FakeDeps(gate={'state': 'ADMITTED_UNRESOLVED', 'cap': 1}), 'gate_not_completed_cap1'),
                 (FakeDeps(gate={'state': 'COMPLETED', 'cap': 2}), 'gate_not_completed_cap1')]
        for d, want in cases:
            self.assertIn(want, pr.drycheck(self.root, d)['blockers'], want)
        (self.root / mig.RUN_PIN_REL).parent.mkdir(parents=True, exist_ok=True)
        (self.root / mig.RUN_PIN_REL).write_text('{}')
        self.assertIn('run_pin_present', pr.drycheck(self.root, FakeDeps())['blockers'])
        (self.root / mig.RUN_PIN_REL).unlink()
        (self.root / pr.GATE_LIVE_REL / 'lease-1.json').write_text('{}')
        self.assertIn('gate_lease_present', pr.drycheck(self.root, FakeDeps())['blockers'])

    def test_drycheck_migration_states(self):
        self.mrep = dict(self.mrep, already_migrated=True)
        self.assertIn('activation_already_migrated', pr.drycheck(self.root, FakeDeps())['blockers'])
        self.mrep = dict(self.mrep, already_migrated=False, blockers=['release_not_applied'])
        self.assertIn('migration_blocked', pr.drycheck(self.root, FakeDeps())['blockers'])

    def test_apply_order_stop_then_migrate_then_one_start(self):
        d = FakeDeps()
        rc, rec = self.run_apply(d)
        self.assertEqual(rc, 0, rec)
        self.assertEqual(rec['result'], 'RELOADED')
        self.assertEqual(d.kills, [500, pr.ACTOR_PID])                 # child first, exact owned tree only
        self.assertNotIn(pr.TUNNEL_PID, d.kills)
        self.assertEqual(self.order, [('migrate', True, [500, pr.ACTOR_PID], [])])   # stopped, not yet started
        self.assertEqual(len(d.starts), 1)
        self.assertTrue(all(rec['verify'].values()), rec['verify'])
        self.assertEqual(rec['readback']['marker_pid'], 7777)
        self.assertEqual(rec['signer_route_claim'], 'not_established_by_marker_signer_class')
        self.assertTrue(Path(rec['receipt']).exists())

    def test_apply_refuses_unaccepted_mismatch_and_reuse(self):
        d = FakeDeps()
        self.deps, self.mrc = d, 0
        rep, ap = self.approve(d)
        bad = self.root / 'bad.json'
        bad.write_text(json.dumps(dict(pr.approval_obj(rep), accepted=False)))
        self.assertEqual(pr.apply(self.root, bad, 'm', d)[1]['refused'], 'approval_not_accepted_true')
        other = dict(pr.approval_obj(rep), binding_sha256='0' * 64)
        bad.write_text(json.dumps(other))
        self.assertEqual(pr.apply(self.root, bad, 'm', d)[1]['refused'], 'approval_binding_mismatch')
        fresh = lambda: FakeDeps([procs(), procs(), procs(actor=False)])
        self.assertEqual(pr.apply(self.root, ap, self.mig_ap, fresh())[0], 0)
        self.assertEqual(pr.apply(self.root, ap, self.mig_ap, fresh())[1]['refused'], 'approval_already_consumed')
        self.assertEqual(d.kills, [])

    def test_apply_stop_incomplete_does_not_migrate_or_start(self):
        d = FakeDeps([procs(), procs(), procs()])                       # actor survives kill
        rc, rec = self.run_apply(d)
        self.assertEqual((rc, rec['result']), (4, 'STOP_INCOMPLETE_NOT_MIGRATED_NOT_STARTED'))
        self.assertEqual((self.order, d.starts), ([], []))

    def test_apply_migration_failure_does_not_start(self):
        d = FakeDeps()
        rc, rec = self.run_apply(d, mrc=4)
        self.assertEqual((rc, rec['result']), (4, 'MIGRATION_FAILED_ACTOR_STOPPED_NOT_STARTED'))
        self.assertEqual(d.starts, [])

    def test_apply_status_unverified(self):
        self.status = {'already_migrated': True, 'probe': {'loader_ok': True, 'activated': False}}
        rc, rec = self.run_apply(FakeDeps())
        self.assertEqual((rc, rec['result']), (5, 'RELOADED_ACTOR_UNVERIFIED'))
        self.assertFalse(rec['verify']['activated'])

    def test_approve_cli_requires_exact_confirm(self):
        out = self.root / 'a.json'
        with mock.patch('builtins.print'):
            self.assertEqual(pr.main(['--root', str(self.root), 'approve', '--confirm', 'x', '--out', str(out)], FakeDeps()), 3)
            rep = pr.drycheck(self.root, FakeDeps())
            self.assertEqual(pr.main(['--root', str(self.root), 'approve', '--confirm', rep['binding_sha256'], '--out', str(out)], FakeDeps()), 0)
        self.assertTrue(json.loads(out.read_text())['accepted'])

    def test_actor_cmd_tokens(self):
        r = self.root
        absq = '"%s" -s -u "%s" --run' % (PY, r / pr.LAUNCH_REL)
        self.assertTrue(pr.actor_cmd_ok(REL_CMD, r))                                    # real unquoted form
        self.assertTrue(pr.actor_cmd_ok(absq, r))                                       # quoted absolute form
        self.assertTrue(pr.actor_cmd_ok(REL_CMD.replace('\\', '/'), r))                 # slash-normalised
        for bad in (REL_CMD.replace('FORGE_ONCE_1575716834458468373', 'FORGE_ONCE_other'),   # foreign task path
                    REL_CMD.replace('--run', '--test'), REL_CMD + ' --run', REL_CMD.replace(' -s -u', ''),
                    REL_CMD.replace('python.exe', 'pythonw.exe'),
                    '"%s" -s -u "C:\\elsewhere\\launch_gated.py" --run' % PY, ''):
            self.assertFalse(pr.actor_cmd_ok(bad, r), bad)

    def test_drycheck_unquoted_positive_foreign_negative(self):
        self.assertEqual(pr.drycheck(self.root, FakeDeps([procs(cmd=REL_CMD)]))['blockers'], [])
        foreign = REL_CMD.replace('FORGE_ONCE_1575716834458468373', 'FORGE_ONCE_x')
        self.assertIn('actor_identity_mismatch', pr.drycheck(self.root, FakeDeps([procs(cmd=foreign)]))['blockers'])

    def test_drycheck_source_hash_missing_fails_closed(self):
        (self.root / pr.LAUNCH_REL).unlink()
        rep = pr.drycheck(self.root, FakeDeps())
        self.assertIn('source_hash_missing', rep['blockers'])
        self.assertIsNone(rep['binding']['sources'][pr.LAUNCH_REL])
        self.assertEqual((rep['binding']['init_id'], rep['binding']['ledger']), ('220c', {'unresolved': []}))
        with mock.patch.object(mig, 'init_id_of', return_value=None):
            self.assertIn('init_or_ledger_unbound', pr.drycheck(self.root, FakeDeps())['blockers'])

    def test_migration_approval_checked_before_any_kill(self):
        for case in ('missing', 'mismatch', 'accepted_false'):
            d = FakeDeps()
            self.deps, self.mrc = d, 0
            rep, ap = self.approve(d)
            m = self.root / ('m-%s.json' % case)
            if case == 'mismatch':
                m.write_text(json.dumps(dict(mig.approval_obj(self.mrep, True), binding_sha256='0' * 64)))
            elif case == 'accepted_false':
                m.write_text(json.dumps(mig.approval_obj(self.mrep, False)))
            rc, out = pr.apply(self.root, ap, m, d)
            self.assertEqual(rc, 3, case)
            self.assertTrue(out['refused'].startswith('migration_approval_'), out)
            self.assertEqual((d.kills, d.starts, self.order), ([], [], []), case)       # zero kills
        self.assertFalse(list((self.root / pr.RECEIPTS_REL).glob('RELOAD-CONSUMED-*')))   # approval not burnt

    def test_loader_only_proof_is_not_actor_proof(self):
        """Status/loader OK but no actual new actor -> never RELOADED (fullapply's simulated marker is loader-only)."""
        cases = {'no_actor': dict(post=procs(actor=False)),
                 'no_marker': dict(marker={}),
                 'stale_marker': dict(marker=good_marker(at=NOW - 5)),
                 'old_marker_pid': dict(marker=good_marker(pid=pr.ACTOR_PID, at=pr.ACTOR_BIRTH + 1)),
                 'marker_check_false': dict(marker=good_marker(checks=dict({k: True for k in pr.MARKER_CHECKS}, signer_installed=False))),
                 'marker_check_missing': dict(marker=good_marker(checks={k: True for k in pr.MARKER_CHECKS[:4]})),
                 'wrong_marker': dict(marker=good_marker(marker='other/v1')),
                 'foreign_cmd': dict(post=procs(actor=False, new={'cmd': REL_CMD.replace('FORGE_ONCE_1575716834458468373', 'X')})),
                 'old_birth': dict(post=procs(actor=False, new={'birth': NOW - 1})),
                 'not_child_of_start': dict(post=procs(actor=False, new={'ppid': 1})),
                 'unrelated_matching_actor_sibling': dict(post=procs(actor=False, new={'ppid': 3})),
                 'redirector_not_under_start': dict(post=procs(actor=False, new={}, redirector={'ppid': 1})),
                 'redirector_pid_reuse_older_birth': dict(post=procs(actor=False, new={}, redirector={'birth': NOW + 0.1})),
                 'start_pid_gone': dict(post={k: v for k, v in procs(actor=False, new={}).items() if k != 4242}),
                 'two_actors': dict(post={**procs(actor=False, new={}), 8888: {'pid': 8888, 'ppid': 1, 'birth': NOW + 3, 'cmd': REL_CMD}}),
                 'tunnel_changed': dict(post=procs(actor=False, tunnel=False, new={})),
                 'gate_reset': dict(gate_after={'state': 'OPEN', 'cap': 1})}
        for name, kw in cases.items():
            gate_after = kw.pop('gate_after', None)
            d = FakeDeps(**kw)
            if gate_after:
                d.gate_status = lambda d=d, g=gate_after: g if d.starts else {'state': 'COMPLETED', 'cap': 1}
            rc, rec = self.run_apply(d)
            self.assertEqual((rc, rec['result']), (5, 'RELOADED_ACTOR_UNVERIFIED'), name)
            self.assertEqual(len(d.starts), 1, name)                                    # ONE start, never retried
            self.assertTrue(rec['verify']['loader_ok'] and rec['verify']['activated'], name)
            self.order.clear()
            for f in (self.root / pr.RECEIPTS_REL).glob('RELOAD-CONSUMED-*'):
                f.unlink()

    def test_apply_direct_and_intermediate_launcher_reloaded(self):
        for name, post in (('direct', procs(actor=False, new={})),
                           ('venv_redirector', procs(actor=False, new={}, redirector={}))):
            d = FakeDeps(post=post)
            rc, rec = self.run_apply(d)
            self.assertEqual((rc, rec['result']), (0, 'RELOADED'), (name, rec.get('verify')))
            self.assertTrue(rec['verify']['pid_descendant_of_started_cmd'], name)
            self.assertTrue(all(rec['verify'].values()), (name, rec['verify']))
            self.assertEqual(rec['readback']['new_actor']['pid'], 7777, name)
            self.assertEqual(len(d.starts), 1, name)
            self.order.clear()
            for f in (self.root / pr.RECEIPTS_REL).glob('RELOAD-CONSUMED-*'):
                f.unlink()

    def test_run_pin_after_reload_is_unverified(self):
        d = FakeDeps()
        orig = d.start

        def start(root):
            (self.root / mig.RUN_PIN_REL).parent.mkdir(parents=True, exist_ok=True)
            (self.root / mig.RUN_PIN_REL).write_text('{}')
            return orig(root)
        d.start = start
        rc, rec = self.run_apply(d)
        self.assertEqual((rc, rec['verify']['run_pin_absent']), (5, False))


if __name__ == '__main__':
    unittest.main(verbosity=2)
