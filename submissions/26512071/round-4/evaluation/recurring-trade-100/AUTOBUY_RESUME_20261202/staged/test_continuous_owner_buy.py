"""Offline tests for continuous_owner_buy. Two tiers, stated honestly:
GENUINE runner reuse: the unmodified PARENT_NEXT_WINDOW_RUN.run(True) executes in a fresh module copy (real pin check,
  real window claim, real execute-approval fill + real batch_capture.execute_approval_problems, real fixture-DB
  ledger readback) with FAKE market HTTP and FAKE local prepare/decide/execute RPC (test_parent_next_window.Env).
  Paid-unit counts in the success test are SIMULATED on top of the real fixture readback; no payment exists.
SYNTHETIC: fixture-only sleeping child process for the timeout/tree-kill/latch path.
No network, no live DB, no model, no quote, no payment."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]), str(HERE.parents[5] / 'scripts/round4')]
import test_parent_next_window as P  # noqa: E402
import continuous_owner_buy as C  # noqa: E402

ob, cli, capture, transport = P.ob, P.cli, P.capture, P.transport
RESTOCK = C.MARKET + '/api/restock'
W1 = P.OPEN
W2 = dict(P.OPEN, now=P.NOW + 1000, opens_at=P.NOW + 990, closes_at=P.NOW + 1170)
ROOT_FILES = [HERE / 'PARENT_NEXT_WINDOW_CONTROL.json', HERE / 'PARENT_NEXT_WINDOW_CLAIM.json']
SLEEPER = ('import subprocess,sys,time\n'
           'g=subprocess.Popen([sys.executable,"-c","import time; time.sleep(120)"])\n'
           'print(g.pid,flush=True)\ntime.sleep(120)\n')


class Base(P.Env):
    def setUp(self):
        super().setUp()
        t = Path(self.tmp.name)
        self.approval = t / 'continuous_approval.json'
        self.root_before = {str(p): (p.read_bytes() if p.exists() else None) for p in ROOT_FILES}
        extra = [patch.object(C, 'STATE', t / 'state'), patch.object(C, 'APPROVAL', self.approval),
                 patch.object(C, 'http_json', self.http), patch.object(C, 'configure_runner', self.configure)]
        for p in extra:
            p.start()
        self.patches += extra
        self.write_approval()

    def tearDown(self):
        self.assertEqual({str(p): (p.read_bytes() if p.exists() else None) for p in ROOT_FILES}, self.root_before)
        super().tearDown()

    def configure(self, mod):
        mod.http_json = self.http
        mod.ANCHOR = Path(self.tmp.name) / 'anchor.json'
        self.cur = mod

    def write_approval(self, **kw):
        a = C.template(C.load_runner())
        a.update(accepted=True)
        a.update(kw)
        self.approval.write_text(json.dumps(a), encoding='utf-8')

    def prepare(self, now=None):
        self.calls.append('prepare')
        assert cli.KNOWN_READY_SKUS == [] and cli.CATALOG_SOURCE.parent == self.cur.WORK
        assert cli.bc.probe_db_status is not self.globals_before[3]
        return {'prepared': True, 'source_manifest_sha256': transport.source_manifest_sha()}

    def tick(self, windows, runner=None):
        self.windows = list(windows)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = C.tick(runner or C.run_window)
        return rc, buf.getvalue()

    def counters(self):
        return self.calls.count('prepare'), self.calls.count('decide'), len(self.executed)

    def assertZero(self):
        self.assertEqual(self.counters(), (0, 0, 0))     # model / quote+pay (cmd_execute) never reached

    def wdir(self, w):
        return C.STATE / 'windows' / f"r4_{w['closes_at']}"


class TestNegatives(Base):
    def test_future_cold_closed_missing_approval_is_silent(self):
        self.approval.unlink()
        rc, out = self.tick([P.CLOSED])
        self.assertEqual((rc, out), (0, ''))
        self.assertEqual(self.calls, [RESTOCK])
        self.assertFalse(C.STATE.exists())
        self.assertZero()

    def test_out_of_round_stops_without_other_calls(self):
        for w in (dict(W1, round=5), {k: v for k, v in W1.items() if k != 'round'}, dict(P.CLOSED, round=3)):
            with self.subTest(w=w):
                self.calls.clear()
                rc, out = self.tick([w])
                self.assertEqual(rc, 2)
                self.assertIn('out_of_round_stop', out)
                self.assertEqual(self.calls, [RESTOCK])
        self.assertZero()

    def test_missing_approval_open_window_blocked(self):
        self.approval.unlink()
        rc, out = self.tick([W1])
        self.assertEqual(rc, 2)
        self.assertIn('continuous_approval_missing', out)
        self.assertFalse((C.STATE / 'windows').exists())
        self.assertZero()

    def test_source_or_pin_changed_blocked(self):
        for kw in ({'accepted': False}, {'source_manifest_sha256': '1' * 64}, {'runner_script_sha256': '0' * 64},
                   {'continuous_script_sha256': '0' * 64}, {'sdk_market_kit_sha256': '2' * 64},
                   {'owner_message_id': P.R.OWNER_ID}, {'previous_owner_message_id': 'x'},
                   {'budget_increase': True}, {'db_path': 'other.sqlite3'}, {'lifetime_cap_wei': str(10 ** 30)}):
            with self.subTest(kw=kw):
                self.write_approval(**kw)
                rc, out = self.tick([W1])
                self.assertEqual(rc, 2)
                self.assertIn('continuous_approval_invalid', out)
                self.assertFalse(self.wdir(W1).exists())
        self.assertZero()

    def test_unknown_before_latches_and_stays_latched(self):
        self.ledger_unknown = True
        rc, out = self.tick([W1])
        self.assertEqual(rc, 2)
        self.assertIn('UNKNOWN_allstop_parent_reconcile', out)
        self.assertTrue((C.STATE / 'LATCH.json').exists())
        self.ledger_unknown = False
        rc, out = self.tick([W2, W2, W2])
        self.assertIn('global_latch_parent_reconcile_required', out)
        self.assertZero()

    def test_budget_expired_blocked(self):
        status = {'committed_wei': ob.CAP_WEI - C.GAS_RESERVE_CREDITS * ob.CREDIT_WEI, 'remaining_wei': C.GAS_RESERVE_CREDITS * ob.CREDIT_WEI,
                  'unresolved': 0}
        with patch.object(ob, 'ledger_status', lambda con: dict(status)):
            rc, out = self.tick([W1])
        self.assertEqual(rc, 2)
        self.assertIn('lifetime100_budget_exhausted_stop', out)
        self.assertZero()

    def test_overlap_live_holder_silent_zero(self):
        C.STATE.mkdir(parents=True)
        lock = {'pid': os.getpid(), 'birth': C.birth(os.getpid()), 'created': 0, 'argv': []}
        (C.STATE / 'GLOBAL.lock').write_text(json.dumps(lock))
        rc, out = self.tick([W1, W1, W1])
        self.assertEqual((rc, out), (0, ''))
        self.assertEqual(json.loads((C.STATE / 'GLOBAL.lock').read_bytes()), lock)
        self.assertZero()

    def test_dead_holder_never_stolen(self):
        C.STATE.mkdir(parents=True)
        for lock in ({'pid': os.getpid(), 'birth': 1}, {'pid': 999999991, 'birth': 5}):
            with self.subTest(lock=lock):
                (C.STATE / 'GLOBAL.lock').write_text(json.dumps(lock))
                rc, out = self.tick([W1])
                self.assertEqual(rc, 2)
                self.assertIn('global_lock_dead_or_unreadable_holder_manual_reconcile', out)
                self.assertEqual(json.loads((C.STATE / 'GLOBAL.lock').read_bytes()), lock)
        self.assertZero()

    def test_existing_window_claim_silent_zero(self):
        self.wdir(W1).mkdir(parents=True)
        (self.wdir(W1) / 'WINDOW_CLAIM.json').write_text('{}')
        rc, out = self.tick([W1, W1, W1])
        self.assertEqual((rc, out), (0, ''))
        self.assertZero()

    def test_short_window_silent_no_claim(self):
        rc, out = self.tick([dict(W1, closes_at=P.NOW + 30)])
        self.assertEqual((rc, out), (0, ''))
        self.assertFalse((C.STATE / 'windows').exists())
        self.assertZero()

    def test_child_timeout_kills_tree_and_latches(self):
        runner = lambda wid: C.child_runner(wid, argv=[sys.executable, '-c', SLEEPER], timeout=3)  # noqa: E731
        rc, out = self.tick([W1], runner)
        self.assertEqual(rc, 2)
        self.assertIn('execution_timeout_uncertain', out)
        self.assertTrue((C.STATE / 'LATCH.json').exists())
        grandchild = int((self.wdir(W1) / 'child_stdout.txt').read_text().split()[0])
        self.assertIsNone(C.birth(grandchild))           # no child left after timeout
        self.assertZero()

    def test_window_child_rejects_bad_or_unclaimed_window(self):
        with self.assertRaises(ValueError):
            C.main(['--window-child', '..\\x'])
        with self.assertRaises(RuntimeError):
            C.main(['--window-child', 'r4_1'])
        self.assertZero()


class TestGenuineRunner(Base):
    def test_supply_closed_429_silent_never_retried(self):
        self.exec_result = {'ok': False, 'executed': 'halted_see_ledger', 'detail': 'quote_refused:supply_closed:429'}
        self.assertEqual(self.tick([W1, W1, W1]), (0, ''))
        self.assertEqual(self.tick([W1, W1, W1]), (0, ''))     # same window: claim persists, no retry
        self.assertEqual(self.counters(), (1, 1, 1))
        self.assertFalse((C.STATE / 'LATCH.json').exists())

    def test_execute_ok_without_db_receipt_is_not_clean(self):
        rc, out = self.tick([W1, W1, W1])
        self.assertEqual(rc, 2)
        self.assertIn('"latched": true', out)
        rc, out = self.tick([W2, W2, W2])
        self.assertIn('global_latch_parent_reconcile_required', out)
        self.assertEqual(self.counters(), (1, 1, 1))

    def test_unknown_after_execute_latches(self):
        self.unknown_after = True
        rc, out = self.tick([W1, W1, W1])
        self.assertEqual(rc, 2)
        self.assertIn('UNKNOWN_after_window', out)
        self.assertEqual(len(self.executed), 1)

    def test_runner_exception_latches(self):
        with patch.object(cli, 'cmd_decide', side_effect=RuntimeError('rpc_down')):
            rc, out = self.tick([W1, W1, W1])
        self.assertEqual(rc, 2)
        self.assertIn('halted_no_automatic_retry', out)
        self.assertEqual(self.executed, [])

    def test_model_declines_silent_but_claimed(self):
        self.decision_ok = False
        self.assertEqual(self.tick([W1, W1, W1]), (0, ''))
        self.assertTrue((self.wdir(W1) / 'WINDOW_CLAIM.json').exists())
        self.assertEqual(self.counters(), (1, 1, 0))

    def test_real_fixture_readback(self):
        rb = C.readback(C.load_runner())
        self.assertEqual((rb['paid_batch_units'], rb['hold_receipts'], rb['ledger']['unresolved']), (0, [], 0))


class TestTwoWindows(Base):
    def setUp(self):
        super().setUp()
        real = C.readback

        def simulated(R):                                    # SIMULATED paid rows on top of real fixture readback
            r = real(R)
            n = 3 * len(self.executed)
            r['paid_batch_units'] += n
            r['hold_receipts'] += [[i, 'Gmodel01', f'q{i}', f'0xtx{i}', 'held_pending_registration', 0]
                                   for i in range(n)]
            return r
        p = patch.object(C, 'readback', simulated)
        p.start()
        self.patches.append(p)

    def test_two_successive_windows(self):
        checked = []
        real = capture.execute_approval_problems

        def spy(path, cap, sm):
            checked.append(real(path, cap, sm))
            return checked[-1]
        with patch.object(capture, 'execute_approval_problems', spy):
            rc, out = self.tick([W1, W1, W1])
            self.assertEqual(rc, 0)
            r1 = json.loads(out)
            self.assertEqual(self.tick([W1, W1, W1]), (0, ''))   # same window again: zero activity
            self.assertEqual(self.counters(), (1, 1, 1))
            rc, out = self.tick([W2, W2, W2])
            r2 = json.loads(out)
        self.assertEqual(checked, [[], []])                      # real execute-approval contract accepted
        self.assertEqual((r1['state'], r2['state']), ('PAID_HOLD_RECEIPT', 'PAID_HOLD_RECEIPT'))
        self.assertEqual(r1['new'], {'paid_units': 3, 'hold_receipts': 3, 'ready_false': 3})
        self.assertEqual(r2['new'], {'paid_units': 3, 'hold_receipts': 3, 'ready_false': 3})
        self.assertEqual(r2['total'], {'paid_units': 6, 'hold_receipts': 6, 'ready_false': 6})
        self.assertEqual(r1['market_decision']['proposed_purchase_qty'], 3)
        self.assertEqual([a['max_units'] for a in self.approvals], [3, 3])   # model quantity, no wrapper ceiling
        self.assertEqual(self.counters(), (2, 2, 2))
        for w in (W1, W2):
            ctl = json.loads((self.wdir(w) / 'PARENT_NEXT_WINDOW_CONTROL.json').read_bytes())
            self.assertEqual(ctl['owner_message_id'], P.R.OWNER_ID)
            self.assertEqual(ctl['script_sha256'], C.sha(C.RUNNER))
            self.assertTrue((self.wdir(w) / 'PARENT_NEXT_WINDOW_CLAIM.json').exists())
        self.assertFalse(transport.EXECUTE_APPROVAL.exists())
        self.assertFalse((C.STATE / 'GLOBAL.lock').exists())
        self.assertFalse((C.STATE / 'LATCH.json').exists())
        self.assertEqual(P.R.WORK, Path(self.tmp.name))           # original module globals untouched
        self.assertEqual((cli.CATALOG_SOURCE, cli.BUYER_POSTS_SOURCE, cli.KNOWN_READY_SKUS, cli.bc.probe_db_status),
                         self.globals_before)


class TestLauncher(unittest.TestCase):
    def test_exact_launcher_clean_under_pythonpath_contamination(self):
        job_file = json.loads((HERE / 'CONTINUOUS_BUY_CRON_JOB.json').read_bytes())
        self.assertIs(job_file['registered'], False)
        (job,) = job_file['jobs']
        self.assertEqual((job['schedule'], job['no_agent'], job['workdir'], job['max_runtime_s']),
                         ('* * * * *', True, str(HERE), C.MAX_RUNTIME_S))
        self.assertEqual(job['argv'], C.LAUNCH_ARGV)
        self.assertEqual(job['argv'], [str(C.PYTHON), '-I', 'CONTINUOUS_BUY_LAUNCH.py'])
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            # Inherited contamination: sitecustomize + shadow project modules that would mark/abort if imported.
            marker = Path(t) / 'CONTAMINATION_LOADED'
            evil = f'open({str(marker)!r}, "a").write(__name__)\nraise SystemExit(97)\n'
            for name in ('sitecustomize', 'usercustomize', 'owner_batch', 'decision_transport_launch'):
                (Path(t) / f'{name}.py').write_text(evil, encoding='utf-8')
            # Zero network: every request goes to a refused local proxy; restock fails before lock/state/model.
            env = dict(os.environ, PYTHONPATH=t, PYTHONSTARTUP=str(Path(t) / 'sitecustomize.py'),
                       PYTHONUSERBASE=t, HTTPS_PROXY='http://127.0.0.1:9', HTTP_PROXY='http://127.0.0.1:9',
                       NO_PROXY='')
            state_before = C.STATE.exists()
            r = subprocess.run(job['argv'], cwd=job['workdir'], env=env, capture_output=True, timeout=60)
            self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else '')
            self.assertEqual(r.returncode, 2, r.stderr[-500:])
            (row,) = [json.loads(x) for x in r.stdout.splitlines() if x.strip()]
            self.assertEqual(row, {'state': 'BLOCKED', 'reason': 'wrapper_error_no_retry',
                                   'error_class': 'URLError'})
            self.assertEqual(C.STATE.exists(), state_before)
            # The same contamination is live without -I: proves the fixture is real, and the launcher refuses.
            r2 = subprocess.run([str(C.PYTHON), 'CONTINUOUS_BUY_LAUNCH.py'], cwd=job['workdir'],
                                env=dict(env, PYTHONPATH=''), capture_output=True, timeout=60)
            self.assertEqual((r2.returncode, json.loads(r2.stdout)),
                             (2, {'state': 'BLOCKED', 'reason': 'launcher_not_isolated'}))
            r3 = subprocess.run([str(C.PYTHON), '-c', 'import sitecustomize'], env=env, capture_output=True)
            # Python runs sitecustomize during startup: SystemExit(97) there is
            # reported as fatal site-import failure (exit 1), before -c executes.
            # Keep the poison control semantic: either explicit import exits97,
            # or startup exits1 with the exact intended poison exception.
            if r3.returncode == 1:
                self.assertIn(b'SystemExit: 97', r3.stderr)
                self.assertIn(b'sitecustomize', r3.stderr)
            else:
                self.assertEqual(r3.returncode, 97)
            self.assertTrue(marker.exists())
            self.assertIn('sitecustomize', marker.read_text())
            self.assertEqual(C.STATE.exists(), state_before)

    def test_launcher_child_command_and_env_are_clean(self):
        import CONTINUOUS_BUY_LAUNCH as L
        self.assertEqual(L.command(), [sys.executable, '-I', str(HERE / 'continuous_owner_buy.py'), '--run'])
        with patch.dict(os.environ, {'PYTHONPATH': 'x', 'PYTHONHOME': 'x', 'pythonstartup': 'x',
                                          '__PYVENV_LAUNCHER__': 'x', 'KEEP_ME': '1'}):
            e = L.clean_env()
        self.assertFalse([k for k in e if k.upper().startswith(('PYTHON', '__PYVENV'))])
        self.assertEqual(e['KEEP_ME'], '1')
        self.assertEqual(L.PYTHON, C.PYTHON)


class TestBindingHardening(Base):
    """Hermes acceptance hardening of the actual reused runner; no live finance."""
    def test_new_window_seen_by_runner_stops_before_model(self):
        rc, out = self.tick([W1, W2])
        self.assertEqual(rc, 2)
        self.assertIn('latched', out)
        self.assertZero()

    def test_round_changed_inside_runner_stops_before_model(self):
        rc, out = self.tick([W1, dict(W1, round=5)])
        self.assertEqual(rc, 2)
        self.assertZero()

    def test_standalone_sdk_changed_after_decide_stops_execute(self):
        real_sha, real_decide = C.sha, self.decide
        changed = [False]
        def decide(port=None):
            result = real_decide(port)
            changed[0] = True
            return result
        def sha(p):
            return '0' * 64 if changed[0] and Path(p) == C.SDK_MARKET_KIT else real_sha(p)
        with patch.object(cli, 'cmd_decide', decide), patch.object(C, 'sha', sha):
            rc, out = self.tick([W1, W1, W1])
        self.assertEqual(rc, 2)
        self.assertEqual(self.counters(), (1, 1, 0))
        self.assertIn('latched', out)

    def test_direct_child_existing_claim_without_live_owner_blocked(self):
        self.wdir(W1).mkdir(parents=True)
        (self.wdir(W1) / 'WINDOW_CLAIM.json').write_text('{}')
        self.assertTrue(C.child_owner_problems(f"r4_{W1['closes_at']}"))
        result = C.run_window(f"r4_{W1['closes_at']}")
        self.assertEqual(result['state'], 'child_approval_invalid_no_quote')
        self.assertZero()


class TestLauncherHardening(unittest.TestCase):
    def test_timeout_tree_cleanup_latches_and_does_not_echo_secret(self):
        import tempfile
        import CONTINUOUS_BUY_LAUNCH as L
        with tempfile.TemporaryDirectory() as t:
            pidfile = Path(t) / 'grandchild.pid'
            code = SLEEPER.replace('print(g.pid,flush=True)',
                                   f'open({str(pidfile)!r}, "w").write(str(g.pid))')
            with patch.object(L, 'HERE', Path(t)):
                rc, text = L.supervise([sys.executable, '-c', code], timeout=3)
            result = json.loads(text)
            self.assertIsNone(C.birth(int(pidfile.read_text())))
            self.assertEqual(rc, 3)
            self.assertEqual(result['cleanup'], 'owned_tree_terminated')
            self.assertIsNone(C.birth(result['pid']))
            self.assertTrue((Path(t) / 'CONTINUOUS_BUY_STATE/LATCH.json').exists())
            self.assertNotIn('Traceback', text)

    def test_empty_success_is_silent(self):
        import CONTINUOUS_BUY_LAUNCH as L
        self.assertEqual(L.supervise([sys.executable, '-c', 'pass']), (0, ''))

    def test_bad_output_does_not_forward_secrets(self):
        import CONTINUOUS_BUY_LAUNCH as L
        rc, text = L.supervise([sys.executable, '-c', "print('secret-credential-fixture')"])
        self.assertEqual(rc, 2)
        self.assertNotIn('secret-credential-fixture', text)


if __name__ == '__main__':
    unittest.main()
