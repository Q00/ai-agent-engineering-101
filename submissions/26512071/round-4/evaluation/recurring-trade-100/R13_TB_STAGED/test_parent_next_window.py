"""Offline orchestration tests for PARENT_NEXT_WINDOW_RUN.run(True). Fake market HTTP, fake local decide/execute RPC,
isolated sqlite (real owner_batch install + ledger_status), real batch_capture.execute_approval_problems and real
source manifest. No network, no live DB, no quote/pay. Every file write is redirected into a temp dir."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
import test_owner_batch as f  # noqa: E402
import owner_batch as ob  # noqa: E402
import PARENT_NEXT_WINDOW_RUN as R  # noqa: E402

cli, capture, transport = R.cli, R.capture, R.transport
NOW = 1_800_000_000
OPEN = {'round': 4, 'now': NOW, 'open': True, 'opens_at': NOW - 10, 'closes_at': NOW + 170}
CLOSED = {'round': 4, 'now': NOW, 'open': False, 'opens_at': NOW + 600, 'closes_at': NOW + 780}
MODEL = {'sku': 'Gmodel01', 'proposed_purchase_qty': 3, 'expected_resale_credits': 2400, 'lease_id': 'od-lease-x'}


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        t = Path(self.tmp.name)
        self.db = t / 'fixture.sqlite3'
        con = f.make_db(self.db, False)
        ob.install(con, ob.ORIGINAL_INIT_ID, {'accepted': True, 'fixture': True}, NOW, anchor=f.ANCHOR)
        ob.install_hold(con, {'accepted': True, 'owner': ob.HOLD_OWNER_MESSAGE_ID}, NOW)
        con.commit()
        con.close()
        (t / 'snap').mkdir()
        (t / 'snap' / 'demand_observations.json').write_text(json.dumps({'count': 1, 'posts': [
            {'id': 10, 'role': 'buyer', 'text': 'old'}]}), encoding='utf-8')
        (t / 'anchor.json').write_text('{"fixture": true}', encoding='utf-8')
        self.control = t / 'control.json'
        self.write_control()
        self.windows = [OPEN, OPEN]
        self.calls, self.executed, self.approvals = [], [], []
        self.model = dict(MODEL)
        self.decision_ok = True
        self.exec_result = {'ok': True, 'executed': True}
        self.unknown_after = False
        self.ledger_unknown = False
        self.globals_before = (cli.CATALOG_SOURCE, cli.BUYER_POSTS_SOURCE, cli.KNOWN_READY_SKUS, cli.bc.probe_db_status)
        real_ledger = ob.ledger_status

        def ledger(con):
            s = real_ledger(con)
            if self.ledger_unknown or (self.unknown_after and self.executed):
                s['unresolved'] = 1
            return s
        self.patches = [patch.object(R, 'WORK', t), patch.object(R, 'OUT', t / 'out.json'),
                        patch.object(R, 'CLAIM', t / 'claim.json'), patch.object(R, 'CONTROL', self.control),
                        patch.object(R, 'ANCHOR', t / 'anchor.json'), patch.object(R, 'http_json', self.http),
                        patch.object(transport, 'DB_PATH', self.db), patch.object(transport, 'SNAP', t / 'snap'),
                        patch.object(transport, 'CAPTURES', t / 'captures'),
                        patch.object(transport, 'EXECUTE_APPROVAL', t / 'approval.json'),
                        patch.object(transport, 'server_key', lambda: b'fixture-key'),
                        patch.object(cli, 'cmd_prepare_decision', self.prepare),
                        patch.object(cli, 'cmd_decide', self.decide),
                        patch.object(cli, 'cmd_execute', self.execute),
                        patch.object(capture, 'verify_sealed_capture', self.verify),
                        patch.object(capture, 'decision_text', lambda body: json.dumps(body['decision'])),
                        patch.object(ob, 'ledger_status', ledger)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def write_control(self, **kw):
        c = dict(accepted=True, owner_message_id=R.OWNER_ID, source_manifest_sha256=transport.source_manifest_sha(),
                 script_sha256=R.sha(R.__file__))
        c.update(kw)
        self.control.write_text(json.dumps(c), encoding='utf-8')

    # --- fakes -----------------------------------------------------------------------------------------------------
    def http(self, url, timeout=20):
        self.calls.append(url)
        if url == R.CARD_URL:
            return {'maintenance': True, 'products': []}
        path = url[len(R.MARKET):]
        if path == '/api/restock':
            return self.windows.pop(0)
        if path == '/api/catalog':
            return [{'sku': 'Gmodel01', 'name': 'x', 'kind': 'goods', 'list_price': 2000}]
        if path.startswith('/api/forum?'):
            assert 'since=10' in path and 'role=buyer' in path
            return [{'id': 11, 'role': 'buyer', 'text': 'new'}, {'id': 12, 'role': 'shop', 'text': 'not demand'}]
        raise AssertionError(url)

    def prepare(self, now=None):
        self.calls.append('prepare')
        assert cli.KNOWN_READY_SKUS == [] and cli.bc.probe_db_status is not self.globals_before[3]
        assert cli.CATALOG_SOURCE.parent == R.WORK and cli.BUYER_POSTS_SOURCE.parent == R.WORK
        posts = json.loads(cli.BUYER_POSTS_SOURCE.read_bytes())
        assert [p['id'] for p in posts['posts']] == [11, 10] and posts['count'] == 2
        assert json.loads(cli.CATALOG_SOURCE.read_bytes())['catalog'][0]['sku'] == 'Gmodel01'
        return {'prepared': True, 'source_manifest_sha256': transport.source_manifest_sha()}

    def sealed(self):
        return {'body': {'request': {'nonce': 'od-n1', 'lease_id': self.model['lease_id']}, 'decision': self.model},
                'hmac': 'fixture'}

    def decide(self, port=None):
        self.calls.append('decide')
        if not self.decision_ok:
            return {'ok': True, 'decision_available': False, 'query_error': 'fixture'}
        return {'ok': True, 'nonce': 'od-n1', 'decision_available': True,
                'capture_sha256': capture.sha256(capture.canon(self.sealed()))}

    def verify(self, path, key, *, now, snapshot_dir):
        assert Path(path).name == 'od-n1.json'
        return self.sealed()

    def execute(self, nonce=None, port=None):
        self.executed.append(nonce)
        self.approvals.append(json.loads(transport.EXECUTE_APPROVAL.read_bytes()))
        return self.exec_result

    def out(self):
        return json.loads((Path(self.tmp.name) / 'out.json').read_bytes())


class TestOrchestration(Env):
    def test_closed_window_defers_without_claim_or_decision(self):
        self.windows = [CLOSED]
        R.run(True)
        self.assertEqual(self.out()['state'], 'deferred_closed_window_no_quote')
        self.assertFalse(R.CLAIM.exists())
        self.assertNotIn('prepare', self.calls)
        self.assertEqual(self.executed, [])

    def test_open_window_fresh_model_decision_executes_exactly_once(self):
        R.run(True)
        self.assertEqual(self.out()['state'], 'execution_returned_verify_receipts')
        self.assertEqual(self.executed, ['od-n1'])
        self.assertEqual(self.calls.count('prepare'), 1)
        self.assertEqual(self.calls.count('decide'), 1)
        a = self.approvals[0]
        self.assertEqual(a['max_units'], 3)                                 # model quantity, not runner policy
        self.assertEqual(a['pay_limit_credits'], (ob.CAP_WEI - R.GAS_RESERVE_CREDITS * ob.CREDIT_WEI) // ob.CREDIT_WEI)
        self.assertEqual(a['server_nonce'], 'od-n1')
        self.assertEqual(capture.execute_approval_problems.__module__, 'batch_capture')
        self.assertFalse(transport.EXECUTE_APPROVAL.exists())              # one-shot approval removed
        self.assertEqual((cli.CATALOG_SOURCE, cli.BUYER_POSTS_SOURCE, cli.KNOWN_READY_SKUS, cli.bc.probe_db_status),
                         self.globals_before)
        self.assertTrue(R.CLAIM.exists())

    def test_approval_valid_under_real_contract(self):
        captured = []
        real = capture.execute_approval_problems

        def spy(path, cap, sm):
            p = real(path, cap, sm)
            captured.append(p)
            return p
        with patch.object(capture, 'execute_approval_problems', spy):
            R.run(True)
        self.assertEqual(captured, [[]])

    def test_supply_closed_429_is_deferral_without_retry(self):
        self.exec_result = {'ok': False, 'executed': 'halted_see_ledger', 'error': 'Halt',
                            'detail': 'quote_refused:supply_closed:429', 'http_status': 500}
        R.run(True)
        self.assertEqual(self.out()['state'], 'deferred_supply_closed_429_no_retry')
        self.assertEqual(len(self.executed), 1)
        self.assertEqual(self.out()['execution']['detail'], 'quote_refused:supply_closed:429')

    def test_second_run_refused_at_most_one_execute(self):
        R.run(True)
        self.windows = [OPEN, OPEN]
        with self.assertRaises(FileExistsError):
            R.run(True)
        self.assertEqual(len(self.executed), 1)

    def test_stale_or_mismatched_pins_zero_window_activity(self):
        for kw in ({'script_sha256': '0' * 64}, {'source_manifest_sha256': '1' * 64}, {'accepted': False},
                   {'owner_message_id': 'other'}):
            with self.subTest(kw=kw):
                self.calls.clear()
                self.write_control(**kw)
                R.run(True)
                self.assertEqual(self.out()['state'], 'pin_mismatch_reapproval_required_no_quote')
                self.assertNotIn(R.MARKET + '/api/restock', self.calls)
                self.assertEqual(self.executed, [])

    def test_unknown_before_is_allstop(self):
        self.ledger_unknown = True
        R.run(True)
        self.assertEqual(self.out()['state'], 'UNKNOWN_allstop_no_quote')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.executed, [])

    def test_unknown_after_execute_is_allstop(self):
        self.unknown_after = True
        R.run(True)
        self.assertEqual(self.out()['state'], 'UNKNOWN_allstop')

    def test_no_model_decision_no_execute(self):
        self.decision_ok = False
        R.run(True)
        self.assertEqual(self.out()['state'], 'no_valid_market_decision_no_quote')
        self.assertEqual(self.executed, [])

    def test_invalid_model_quantity_no_execute(self):
        for q in (0, '3', None, 2.0):
            with self.subTest(q=q):
                R.CLAIM.unlink(missing_ok=True)
                self.windows = [OPEN, OPEN]
                self.model = dict(MODEL, proposed_purchase_qty=q)
                R.run(True)
                self.assertEqual(self.out()['state'], 'model_quantity_invalid_no_quote')
        self.assertEqual(self.executed, [])

    def test_window_closing_before_execute_no_execute(self):
        self.windows = [OPEN, dict(OPEN, closes_at=NOW + 5)]
        R.run(True)
        self.assertEqual(self.out()['state'], 'window_ended_before_execution_no_quote')
        self.assertEqual(self.executed, [])

    def test_short_window_no_claim(self):
        self.windows = [dict(OPEN, closes_at=NOW + 30)]
        R.run(True)
        self.assertEqual(self.out()['state'], 'deferred_insufficient_window_time_no_quote')
        self.assertFalse(R.CLAIM.exists())

    def test_check_mode_read_only(self):
        R.run(False)
        self.assertEqual(self.calls, [R.CARD_URL])
        self.assertFalse(R.CLAIM.exists())


if __name__ == '__main__':
    unittest.main()
