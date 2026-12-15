"""Offline tests for the owned decision transport. No network, no live server, no actual DB writes: every owned
path and DB is redirected into a temp dir. The model network reply is mocked under the ACTUAL agent_kit.Model."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
sys.path[:0] = [str(HERE), str(ROOT), str(KIT)]
import agent_kit  # noqa: E402
import miniapp  # noqa: E402
import batch_capture as bc  # noqa: E402
import batch_cli as cli  # noqa: E402
import decision_transport_launch as dt  # noqa: E402
import owner_batch as ob  # noqa: E402
import test_owner_batch as f  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

CATALOG = b'{"catalog":[{"sku":"Ge7c7a1f6","name":"fixtureproduct","price":1000}]}'
APPKEY = 'test-app-key-not-real'
SHOP_TOKEN = 'ctx-shop-token-must-not-leak'


def decision_text(req, **kw):
    d = {'schema': ob.DECISION_SCHEMA, 'lease_id': req['lease_id'], 'server_nonce': req['nonce'],
         'catalog_snapshot_sha256': req['catalog_snapshot_sha256'], 'demand_source_sha256': req['demand_source_sha256'],
         'demand_source_id': 'post-1', 'demand_kind': 'customer_request', 'sku': 'Ge7c7a1f6',
         'customer_explicit_qty': 2, 'customer_conditions': {'grade': None, 'max_credits': None, 'min_life_s': None},
         'proposed_purchase_qty': 2, 'proposed_purchase_qty_label': ob.QTY_LABEL, 'resale_credits': 1500,
         'rationale': 'fixture'}
    d.update(kw)
    return json.dumps(d)


class FakeHTTPResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        t = Path(self.td.name)
        owned = t / 'owned'
        catfile, postfile = t / 'catalog.json', t / 'posts.json'
        catfile.write_bytes(CATALOG)
        postfile.write_text(json.dumps({'count': 1, 'posts': [{'id': 'post-1', 'role': 'buyer',
                                                            'text': 'fixtureproduct required'}]}), encoding='utf-8')
        self.p = [patch.object(cli, 'CATALOG_SOURCE', catfile), patch.object(cli, 'BUYER_POSTS_SOURCE', postfile),
                  patch.object(dt, 'OWNED', owned), patch.object(dt, 'SNAP', owned / 'snapshot'),
                  patch.object(dt, 'CAPTURES', owned / 'captures'), patch.object(dt, 'STATES', owned / 'states'),
                  patch.object(dt, 'EXECS', owned / 'executions'), patch.object(dt, 'HMAC_KEY', owned / 'hmac.key'),
                  patch.object(dt, 'EXECUTE_APPROVAL', t / 'EXEC_APPROVAL.json'),
                  patch.object(cli, 'DB_PATH', t / 'absent.sqlite3')]
        for x in self.p:
            x.start()
        self.now = 1_800_000_000.0
        with patch('sys.stdout', io.StringIO()):
            self.snap = cli.cmd_prepare_decision(now=self.now)
        self.sent = []
        self.reply = None

    def tearDown(self):
        for x in reversed(self.p):
            x.stop()
        self.td.cleanup()

    def model(self):
        """The ACTUAL agent_kit.Model on the market desk path, network mocked."""
        m = agent_kit.Model.__new__(agent_kit.Model)
        m.base, m.model, m.key, m.ctx = 'https://desk.invalid/llm/v1', 'market', '', {'tokens': {'shop': SHOP_TOKEN}}
        return m

    def urlopen(self, req, timeout=None):
        body = json.loads(req.data)
        self.sent.append({'url': req.full_url, 'auth': req.get_header('Authorization'), 'body': body})
        content = body['messages'][1]['content']
        if 'STAGE 1/2' in content:
            nonce = content.split('"server_nonce": "')[1].split('"')[0]
            text = json.dumps({'stage': 'search_queries', 'server_nonce': nonce,
                               'queries': [{'post_id': 'post-1', 'terms': ['fixtureproduct']}]})
        else:
            text = self.reply(body) if callable(self.reply) else self.reply
        return FakeHTTPResp(json.dumps({'choices': [{'message': {'content': text}}]}).encode())

    def service(self, ctx=None):
        return dt.DecisionService(agent_kit, self.model(), ctx or {'tokens': {'shop': SHOP_TOKEN}},
                                  clock=lambda: self.now)

    def decide(self, svc=None):
        def reply(body):
            nonce = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
            req = {'nonce': nonce, 'lease_id': self.snap['lease_id'],
                   'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': self.snap['demand_source_sha256']}
            return decision_text(req)
        if self.reply is None:
            self.reply = reply
        with patch.object(agent_kit.urllib.request, 'urlopen', self.urlopen):
            return (svc or self.service()).decide()


class TestSdkModel(Base):
    def test_sdk_source_and_signature(self):
        self.assertEqual(Path(agent_kit.__file__).resolve(), (KIT / 'agent_kit.py').resolve())
        self.assertEqual(agent_kit.Model.complete.__code__.co_varnames[:4], ('self', 'messages', 'max_tokens', 'timeout'))
        self.assertEqual(miniapp.app.__code__.co_varnames[:6], ('root', 'mind', 'toolbox', 'Event', 'name', 'key'))

    def test_actual_model_complete_full_world_format_and_user_only_facts(self):
        code, out = self.decide()
        self.assertEqual(code, 200, out)
        self.assertEqual(len(self.sent), 2)
        msgs = self.sent[-1]['body']['messages']
        self.assertEqual(msgs[0], {'role': 'system', 'content': agent_kit.WORLD + '\n\n' + agent_kit.FORMAT})
        self.assertEqual([m['role'] for m in msgs], ['system', 'user'])
        self.assertIn('FACTS:', msgs[1]['content'])
        self.assertNotIn('FACTS:', msgs[0]['content'])
        self.assertEqual(self.sent[0]['auth'], 'Bearer ' + SHOP_TOKEN)          # authenticated ctx inside server
        self.assertTrue(self.sent[0]['url'].endswith('/chat/completions'))
        self.assertNotIn(SHOP_TOKEN, json.dumps(out))
        self.assertIsNone(out['decision_parse_problem'])


class TestSealedCapture(Base):
    def cap_path(self, out):
        return dt.CAPTURES / (out['nonce'] + '.json')

    def test_valid_capture_verifies(self):
        _, out = self.decide()
        cap = bc.verify_sealed_capture(self.cap_path(out), dt.server_key(), now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertEqual(cap['body']['request']['nonce'], out['nonce'])

    def test_caller_capture_result_still_rejected(self):
        req = bc.CaptureRequest(lease_id='L', catalog_snapshot_sha256='c' * 64, demand_source_sha256='d' * 64,
                                demand_source_count=1, request_nonce='n', request_text='x', issued_at=self.now)
        p = bc.verify_capture(bc.CaptureResult(request=req, raw_response_text='{}', captured_at=self.now))
        self.assertIn('trusted_operator_capture_bridge_not_installed', p)

    def test_forged_unsigned_and_tampered_rejected(self):
        _, out = self.decide()
        path, key = self.cap_path(out), dt.server_key()
        cap = json.loads(path.read_bytes())
        for mutate in (lambda c: c.__setitem__('hmac', '0' * 64),
                       lambda c: c['body'].__setitem__('response_text', c['body']['response_text'] + ' '),
                       lambda c: c['body']['request'].__setitem__('ttl_s', 10 ** 9)):
            c = json.loads(json.dumps(cap))
            mutate(c)
            path.write_bytes(bc.canon(c))
            with self.assertRaises(bc.CaptureRejected) as e:
                bc.verify_sealed_capture(path, key, now=self.now + 1, snapshot_dir=dt.SNAP)
            self.assertEqual(e.exception.reasons, ['signature_invalid'])
        with self.assertRaises(bc.CaptureRejected):           # caller-made raw JSON args never become a capture
            bc.verify_sealed_capture({'body': cap['body'], 'hmac': cap['hmac']}, key, now=self.now,
                                     snapshot_dir=dt.SNAP)

    def test_ttl_snapshot_and_nonce_path_checks(self):
        _, out = self.decide()
        path, key = self.cap_path(out), dt.server_key()
        with self.assertRaises(bc.CaptureRejected) as e:
            bc.verify_sealed_capture(path, key, now=self.now + dt.TTL_S + 1, snapshot_dir=dt.SNAP)
        self.assertIn('ttl_expired', e.exception.reasons)
        other = dt.CAPTURES / 'od-0000.json'
        other.write_bytes(path.read_bytes())
        with self.assertRaises(bc.CaptureRejected) as e:
            bc.verify_sealed_capture(other, key, now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertIn('nonce_path_mismatch', e.exception.reasons)
        (dt.SNAP / 'catalog_raw.json').write_bytes(b'{"skus":[]}')
        with self.assertRaises(bc.CaptureRejected) as e:
            bc.verify_sealed_capture(path, key, now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertIn('snapshot_file_changed:catalog_raw.json', e.exception.reasons)

    def test_wrong_nonce_in_reply_rejected(self):
        self.reply = lambda body: decision_text({'nonce': 'od-attacker', 'lease_id': self.snap['lease_id'],
                                                 'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                                                 'demand_source_sha256': self.snap['demand_source_sha256']})
        _, out = self.decide()
        with self.assertRaises(bc.CaptureRejected) as e:
            bc.verify_sealed_capture(self.cap_path(out), dt.server_key(), now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertIn('decision_binding_mismatch', e.exception.reasons)


class TestOnceOnly(Base):
    def test_duplicate_decide_same_snapshot_refused(self):
        self.assertEqual(self.decide()[0], 200)
        code, out = self.decide()
        self.assertEqual((code, out['error']), (409, 'snapshot_already_used_prepare_again'))
        self.assertEqual(len(self.sent), 2)

    def test_timeout_persisted_never_resubmitted(self):
        calls = []

        class Slow:
            def complete(self, messages, max_tokens=4000, timeout=180):
                calls.append(timeout)
                raise TimeoutError('the model did not answer')
        svc = dt.DecisionService(agent_kit, Slow(), {}, clock=lambda: self.now)
        self.assertEqual(svc.decide()[0], 504)
        self.assertEqual(svc.decide()[0], 409)
        self.assertEqual(calls, [dt.MODEL_DEADLINE_S])
        self.assertLess(dt.MODEL_DEADLINE_S, dt.HTTP_WAIT_S)
        states = [json.loads(p.read_bytes())['status'] for p in dt.STATES.glob('*.json')]
        self.assertEqual(states, ['timeout_no_resubmission'])

    def test_unsealed_snapshot_refused(self):
        m = json.loads((dt.SNAP / 'manifest.json').read_bytes())
        m['body']['lease_id'] = 'attacker'
        (dt.SNAP / 'manifest.json').write_bytes(bc.canon(m))
        code, out = self.decide()
        self.assertEqual((code, out['error']), (409, 'snapshot_unavailable'))
        self.assertEqual(self.sent, [])


class TestNoCallback(Base):
    def test_action_reply_is_parse_only(self):
        ran = []

        class Toolbox:
            def run(self, *a, **k):
                ran.append(a)

            def call(self, *a, **k):
                ran.append(a)
        self.reply = '{"thought":"x","action":"forge","args":{"name":"evil"}}'
        svc = self.service({'tokens': {}, 'toolbox': Toolbox()})
        code, out = self.decide(svc)
        self.assertEqual(code, 200)
        self.assertEqual(out['decision_parse_problem'], 'decision_unparseable')
        self.assertEqual(ran, [])


class TestLocalAuthLayer(Base):
    def client(self, inner_hits):
        async def inner(scope, receive, send):
            inner_hits.append(scope['path'])
            await send({'type': 'http.response.start', 'status': 200, 'headers': []})
            await send({'type': 'http.response.body', 'body': b'orig'})
        layer = dt.OwnedDecisionLayer(inner, self.service(), APPKEY, port=None)
        return TestClient(layer, base_url='http://127.0.0.1:18840', client=('127.0.0.1', 5555))

    def test_protection(self):
        hits = []
        c = self.client(hits)
        ok = {'Cookie': 'miniapp_access=' + APPKEY, 'X-Owner-Decision': '1'}
        self.assertEqual(c.get('/api/state').text, 'orig')                       # original routes untouched
        cases = [({}, 'owner_header_missing'), ({'X-Owner-Decision': '1'}, 'not_authenticated'),
                 ({'Cookie': 'miniapp_access=wrong', 'X-Owner-Decision': '1'}, 'not_authenticated'),
                 (dict(ok, **{'X-Forwarded-For': '1.2.3.4'}), 'proxied_request'),
                 (dict(ok, **{'Cf-Connecting-Ip': '1.2.3.4'}), 'proxied_request'),
                 (dict(ok, Origin='https://evil.example'), 'browser_origin_refused'),
                 (dict(ok, Host='shop.trycloudflare.com'), 'host_not_local')]
        for h, err in cases:
            r = c.get('/api/owned-decision/status', headers=h)
            self.assertEqual((r.status_code, r.json()['error']), (403, err), h)
        r = c.get('/api/owned-decision/status', headers=ok)
        self.assertEqual(r.status_code, 200)
        r = c.post('/api/owned-decision/decide', headers=ok, json={'text': 'caller text'})
        self.assertEqual((r.status_code, r.json()['error']), (400, 'unknown_or_malformed_call'))
        r = c.post('/api/owned-decision/execute', headers=ok, json={'nonce': 'od-x', 'capture': {}})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(hits, ['/api/state'])
        ext = TestClient(dt.OwnedDecisionLayer(lambda *a: None, self.service(), APPKEY),
                         base_url='http://127.0.0.1:18840', client=('8.8.8.8', 1))
        self.assertEqual(ext.get('/api/owned-decision/status', headers=ok).json()['error'], 'client_not_loopback')
        none_key = TestClient(dt.OwnedDecisionLayer(lambda *a: None, self.service(), None),
                              base_url='http://127.0.0.1:18840', client=('127.0.0.1', 1))
        self.assertEqual(none_key.get('/api/owned-decision/status', headers=ok).json()['error'], 'app_key_unavailable')

    def test_patch_wraps_original_factory(self):
        class Mod:
            pass
        mod, got = Mod(), []

        def original(root, mind, toolbox, Event, name='agent', key=None):
            got.append((root, name, key))
            return miniapp.Gate(lambda *a: None, key) if key else object()
        mod.app = original

        class Mind:
            model = 'M'
        with patch.object(dt, 'read_app_key', lambda: APPKEY):
            self.assertIs(dt.install_patch(mod, agent_kit), original)
            web = mod.app('R', Mind(), type('T', (), {'ctx': {'x': 1}})(), None, name='shop', key='K')
        self.assertEqual(got, [('R', 'shop', 'K')])
        self.assertIsInstance(web.inner, miniapp.Gate)
        self.assertEqual(web.service.model, 'M')
        self.assertEqual(web.app_key, 'K')
        with self.assertRaises(RuntimeError):
            dt.install_patch(mod, agent_kit)


class TestExecuteGates(Base):
    def test_no_approval_no_quote_or_pay(self):
        _, out = self.decide()
        with patch.object(dt, 'run_approved', side_effect=AssertionError('paid path reached')):
            code, res = self.service().execute(out['nonce'])
        self.assertEqual((code, res['executed']), (403, False))
        self.assertIn('execute_approval_absent', res['reasons'])
        self.assertFalse(dt.EXECS.exists() and any(dt.EXECS.iterdir()))

    def test_all_false_template_and_wrong_binding_refused(self):
        _, out = self.decide()
        dt.EXECUTE_APPROVAL.write_text(json.dumps(dt.execute_template()), encoding='utf-8')
        with patch.object(dt, 'run_approved', side_effect=AssertionError('paid path reached')):
            code, res = self.service().execute(out['nonce'])
        self.assertEqual(code, 403)
        for r in ('execute_accepted_false', 'quote_accepted_false', 'pay_accepted_false', 'source_manifest_mismatch',
                  'capture_mismatch', 'nonce_or_lease_mismatch'):
            self.assertIn(r, res['reasons'])

    def test_bound_approval_runs_once_no_replay(self):
        _, out = self.decide()
        cap = json.loads((dt.CAPTURES / (out['nonce'] + '.json')).read_bytes())
        req = cap['body']['request']
        a = dict(dt.execute_template(), execute_accepted=True, quote_accepted=True, pay_accepted=True,
                 source_manifest_sha256=dt.source_manifest_sha(), capture_sha256=out['capture_sha256'],
                 server_nonce=req['nonce'], lease_id=req['lease_id'], max_units=2, pay_limit_credits=5000,
                 gas_reserve_credits=1, max_gas_wei=10 ** 15)
        dt.EXECUTE_APPROVAL.write_text(json.dumps(a), encoding='utf-8')
        calls = []
        with patch.object(dt, 'run_approved', lambda nonce, ctx, clk: calls.append(nonce) or ['r1']):
            self.assertEqual(self.service().execute(out['nonce'])[0], 200)
            code, res = self.service().execute(out['nonce'])
        self.assertEqual((code, res['error']), (409, 'execution_already_started_no_replay'))
        self.assertEqual(len(calls), 1)

    def test_cli_execute_fail_closed_offline(self):
        with patch('sys.stdout', io.StringIO()), patch.object(cli, '_rpc', side_effect=AssertionError('rpc')):
            self.assertEqual(cli.cmd_execute()['executed'], False)
            self.assertEqual(cli.cmd_execute('od-1')['reason'], 'fail_closed_no_parent_approval')


class TestProvenanceBeforeDb(Base):
    def test_verified_capture_recorded_same_tx_and_unverified_refused(self):
        _, out = self.decide()
        cap = bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(), now=self.now + 1,
                                       snapshot_dir=dt.SNAP)
        db = Path(self.td.name) / 'fixture.sqlite3'
        con = f.make_db(db, False)
        self.p.append(type('C', (), {'stop': lambda _s: con.close()})())
        ob.install(con, f.INIT, {'owner': '1575881874717548565', 'accepted': True}, f.T0, anchor=f.ANCHOR)
        with self.assertRaises(ob.Halt):
            bc.record_verified_decision(con, {'body': cap['body']}, max_units=2, now=self.now + 1)
        self.assertEqual(con.execute('select count(*) from batch_nonces').fetchone()[0], 0)
        did = bc.record_verified_decision(con, out['nonce'], max_units=2, now=self.now + 1)
        row = con.execute('select server_nonce, provenance from batch_decisions where id=?', (did,)).fetchone()
        self.assertEqual(row, (out['nonce'], ob.DECISION_PROVENANCE))
        with self.assertRaises(ob.Halt):                       # replay of the same capture
            bc.record_verified_decision(con, out['nonce'], max_units=2, now=self.now + 2)
        self.assertEqual(con.execute('select count(*) from batch_decisions').fetchone()[0], 1)


class TestParentIndependentProbes(Base):
    def test_system_reply_envelope_is_parsed_without_dispatch(self):
        def reply(body):
            nonce = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
            payload = json.loads(decision_text(dict(nonce=nonce, lease_id=self.snap['lease_id'],
                catalog_snapshot_sha256=self.snap['catalog_snapshot_sha256'],
                demand_source_sha256=self.snap['demand_source_sha256'])))
            return json.dumps({'thought': 'fixture', 'action': 'reply',
                               'args': {'to': nonce, 'data': payload, 'state': 'completed'}})
        self.reply = reply
        _, out = self.decide()
        cap = bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(),
                                       now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertEqual(json.loads(cap['body']['model_response_text'])['action'], 'reply')
        self.assertEqual(json.loads(cap['body']['response_text'])['sku'], 'Ge7c7a1f6')
        query = {'server_nonce': 'od-x', 'queries': [{'post_id': 'post-1', 'terms': ['fixtureproduct']}]}
        parsed, error = dt.parse_queries(json.dumps({'action': 'reply', 'args': {'to': 'od-x', 'data': query}}), 'od-x')
        self.assertIsNone(error)
        self.assertEqual(parsed[0]['post_id'], 'post-1')
        self.assertEqual(dt.reply_payload(json.dumps({'action': 'forge_tool', 'args': {}}), 'od-x'), '')

    def test_raw_dict_with_fake_hmac_zero_db_writes(self):
        con = f.make_db(Path(self.td.name) / 'raw-reject.sqlite3', False)
        try:
            before = con.total_changes
            with self.assertRaises(ob.Halt):
                bc.record_verified_decision(con, {'body': {}, 'hmac': '0' * 64}, max_units=2, now=self.now)
            self.assertEqual(con.total_changes, before)
        finally:
            con.close()

    def test_actual_wallet_sdk_signer_same_ledger_stops_before_quote(self):
        import maroo
        import native_transport as nt
        _, out = self.decide()
        root = Path(self.td.name) / 'wallet-root'
        root.mkdir()
        # Disposable fixture identity only; never read the owner's key or create a live identity.
        from eth_account import Account
        (root / 'shop_wallet.key').write_text(Account.create().key.hex(), encoding='utf-8')
        wallet = maroo.Wallet.load(root / 'shop_wallet.key')
        db = Path(self.td.name) / 'approved.sqlite3'
        con = f.make_db(db, False)
        con.close()
        cap = json.loads((dt.CAPTURES / (out['nonce'] + '.json')).read_bytes())
        a = dict(dt.execute_template(), execute_accepted=True, quote_accepted=True, pay_accepted=True,
                 source_manifest_sha256=dt.source_manifest_sha(), capture_sha256=out['capture_sha256'],
                 server_nonce=out['nonce'], lease_id=cap['body']['request']['lease_id'], max_units=2,
                 pay_limit_credits=5000, gas_reserve_credits=1, max_gas_wei=10 ** 15,
                 install_batch_amendment={'accepted': True, 'anchor': f.ANCHOR})
        dt.EXECUTE_APPROVAL.write_text(json.dumps(a), encoding='utf-8')
        ctx = {'signer': agent_kit.Signer.__new__(agent_kit.Signer), 'market': 'https://fixture.invalid',
               'tokens': {'shop': SHOP_TOKEN}, 'addresses': {'shop': wallet.address}}
        with patch.object(dt, 'ROOT', root), patch.object(dt, 'DB_PATH', db), \
             patch.object(maroo.Wallet, 'load', wraps=maroo.Wallet.load) as loaded, \
             patch.object(maroo, 'balance', return_value=10 ** 24), \
             patch.object(nt.NativeKit, 'quote', side_effect=AssertionError('quote prohibited')) as quote, \
             patch.object(ob, 'combined_readiness', return_value=lambda sku, facts: 'parent_probe_blocked'):
            with self.assertRaisesRegex(ob.Halt, 'checkout_prepay_readiness_missing:parent_probe_blocked'):
                dt.run_approved(out['nonce'], ctx, lambda: self.now + 1)
            self.assertEqual(loaded.call_count, 1)
            quote.assert_not_called()
        con = ob.connect(db)
        try:
            self.assertEqual(con.execute('select count(*) from batch_decisions').fetchone()[0], 1)
            self.assertEqual(con.execute('select count(*) from batch_units').fetchone()[0], 0)
            self.assertTrue({'batch_tx_intents', 'batch_pay_bindings'} <= ob._tables(con))
        finally:
            con.close()

    def test_search_overflow_not_truncated_and_unknown_pair_refused(self):
        found, refused = dt.search_catalog([{'sku': str(i), 'name': 'broad'} for i in range(26)],
                                          [{'post_id': 'post-1', 'terms': ['broad']}])
        self.assertEqual(found, [])
        self.assertEqual(refused[0]['matches'], 26)
        self.reply = lambda body: decision_text({'nonce': body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0],
                                                'lease_id': self.snap['lease_id'],
                                                'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                                                'demand_source_sha256': self.snap['demand_source_sha256']}, demand_source_id='foreign-post')
        _, out = self.decide()
        with self.assertRaises(bc.CaptureRejected) as raised:
            bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(), now=self.now + 1,
                                     snapshot_dir=dt.SNAP)
        self.assertIn('source_sku_not_in_searched_pairs', raised.exception.reasons)

    def test_original_correction_namespace_and_request_marker(self):
        import runpy
        import importlib
        stage = dt.MAIN_LAUNCH.parents[2]
        with patch.object(sys, 'path', [str(stage)] + sys.path):
            launch = importlib.import_module('scope_launch_candidate')
            seen = []
            saved = launch.TEMPLATE, launch.REQUEST, launch.MARKER_FILE
            try:
                with patch.object(launch, 'run', side_effect=lambda path: seen.append(
                        (path, launch.REQUEST, launch.MARKER_FILE))), \
                     patch.object(sys, 'argv', [str(dt.MAIN_LAUNCH), '--run', '--parent-accepted', 'parent-existing.json']):
                    runpy.run_path(str(dt.MAIN_LAUNCH), run_name='__main__')
                self.assertEqual(seen, [('parent-existing.json', dt.MAIN_LAUNCH.parent / 'GENERATION_REQUEST.txt',
                                         dt.MAIN_LAUNCH.parent / 'scope_candidate_gate_marker.json')])
            finally:
                launch.TEMPLATE, launch.REQUEST, launch.MARKER_FILE = saved


# ---- FRAME_PARSER_FIX: stateless strict reply-frame parser ----
FRAME_FIXTURES = json.loads((Path(__file__).resolve().parent / 'FRAME_PARSER_FIX_fixtures.json').read_text(encoding='utf-8'))


def _fx(i):
    x = FRAME_FIXTURES['fixtures'][i]
    return x['stage1_text'], x['nonce']


class TestFrameParser(unittest.TestCase):
    N = 'od-' + 'a' * 32

    def ok(self, text, nonce=None):
        fr = dt.parse_frame(text, nonce or self.N)
        self.assertEqual(fr['kind'], 'reply', fr['error'])
        return fr

    def bad(self, text, nonce=None):
        fr = dt.parse_frame(text, nonce or self.N)
        self.assertNotEqual(fr['kind'], 'reply')
        self.assertEqual(dt.reply_payload(text, nonce or self.N) if fr['kind'] == 'reject' else '', '')
        return fr

    def test_actual_fixture1_dict_data_outer_brace_missing(self):
        t, n = _fx(0)
        fr = self.ok(t, n)
        self.assertTrue(fr['partial_subdocument_used'])
        i = t.index('"data":') + len('"data":')
        _, j = json.JSONDecoder().raw_decode(t, i)
        self.assertEqual(fr['payload'], t[i:j])                 # exact substring, no dumps normalization
        self.assertEqual(json.loads(fr['payload'])['server_nonce'], n)
        self.assertEqual(fr['original_sha256'], dt.sha256(t))
        self.assertEqual(fr['data_sha256'], dt.sha256(fr['payload']))
        q, err = dt.parse_queries(t, n)
        self.assertIsNone(err)
        self.assertEqual(len(q), 12)

    def test_quoted_fake_envelope_prefix_rejected(self):
        n = self.N
        env = '{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n)
        for t in ('"' + env.replace('"', '\\"') + '" ' + env, 'note: ' + env, '"action" ' + env):
            self.assertEqual(self.bad(t)['error'], 'frame_prefix_not_top_level')
        self.bad('{"thought":"\\"action\\":\\"reply\\""}')

    def test_dangling_field_or_comma_after_args_rejected(self):
        n = self.N
        base = '{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}' % (n, n)
        for tail in (',', ', ', ',"x"', ',"x":', ',"x":"cut', ', Жук'):
            self.assertEqual(self.bad(base + tail)['error'], 'frame_dangling_field')
        self.ok(base)
        self.bad(base.replace('"reply"', '"Reply"'))
        self.bad(base.replace('"to":"%s"' % n, '"to":"%s "' % n))
        self.assertEqual(self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","p":NaN}}}'
                                  % (n, n))['error'], 'frame_nonfinite')

    def test_actual_fixture2_string_data_cyrillic_noise(self):
        t, n = _fx(1)
        fr = self.ok(t, n)
        self.assertTrue(fr['partial_subdocument_used'])
        self.assertEqual(json.loads(fr['payload'])['server_nonce'], n)
        self.assertEqual(fr['payload'], json.loads(t[t.index('"data":') + 7:t.rindex('"}', 0, t.rindex('"}')) + 1]))
        q, err = dt.parse_queries(t, n)
        self.assertIsNone(err)
        self.assertEqual(len(q), 12)

    def test_full_valid_dict_and_string_data(self):
        data = '{"server_nonce": "%s",  "x":1}' % self.N
        fr = self.ok('{"action":"reply","args":{"to":"%s","data":%s}}' % (self.N, data))
        self.assertEqual(fr['payload'], data)
        self.assertFalse(fr['partial_subdocument_used'])
        fr = self.ok(json.dumps({'action': 'reply', 'args': {'to': self.N, 'data': data}}))
        self.assertEqual(fr['payload'], data)

    def test_bare_json_compat(self):
        fr = dt.parse_frame('{"server_nonce":"x","queries":[]}', self.N)
        self.assertEqual(fr['kind'], 'bare')

    def test_duplicate_keys_every_level(self):
        n = self.N
        self.bad('{"action":"reply","action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","to":"%s","data":{"server_nonce":"%s"}}}' % (n, n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"},"data":{}}}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"A","sku":"B"}}}' % (n, n))
        s = '{"server_nonce":"%s","sku":"A","sku":"B"}' % n
        self.assertEqual(self.bad(json.dumps({'action': 'reply', 'args': {'to': n, 'data': s}}))['error'],
                         'frame_data_duplicate_key')
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}' % (n, n)
                 + ',"action":"reply"')

    def test_nonreply_and_fake_keys_in_strings(self):
        n = self.N
        self.bad('{"action":"buy","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n))
        self.bad('{"thought":"x\\",\\"action\\":\\"reply\\",\\"args\\":{\\"to\\":\\"%s\\",\\"data\\":{}}' % n)
        self.bad('{"thought":"\\"action\\":\\"reply\\"","args":{"to":"%s","data":{"server_nonce":"%s"}}' % (n, n))

    def test_cut_args_or_data_and_nonce_mismatch(self):
        n = self.N
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":"{\\"server_nonce\\":\\"%s\\""}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":"{\\"server_nonce\\":\\"%s\\""' % (n, n))
        self.bad('{"action":"reply","args":{"to":"od-wrong","data":{"server_nonce":"%s"}}}' % n)
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"od-wrong"}}' % n)

    def test_financial_id_never_repaired(self):
        n = self.N
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"Ge7c7a1f6}}' % (n, n))
        fr = self.ok('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"Ge7c7a1f 6"}}' % (n, n))
        self.assertEqual(json.loads(fr['payload'])['sku'], 'Ge7c7a1f 6')

    def test_appended_action_or_field_after_junk_rejected(self):
        t, n = _fx(0)
        for tail in (' {"action":"reply","args":{}}', ' Жук "extra": 1', ',"action":"buy"', ' ["x"]'):
            self.bad(t + tail, n)
        full = '{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n)
        self.bad(full + '{"action":"buy"}', n)
        self.ok(t + ' Жук"}', n)                               # Cyrillic noise without structure: transport only


class TestFrameDecisionService(Base):
    def stage1_frame(self, nonce):
        data = {'stage': 'search_queries', 'server_nonce': nonce,
                'queries': [{'post_id': 'post-1', 'terms': ['fixtureproduct']}]}
        return '{"thought":"t","action":"reply","args":' + json.dumps({'to': nonce, 'data': data})   # outer } missing

    def urlopen(self, req, timeout=None):
        body = json.loads(req.data)
        content = body['messages'][1]['content']
        if 'STAGE 1/2' in content:
            self.sent.append({'stage': 1})
            nonce = content.split('"server_nonce": "')[1].split('"')[0]
            text = self.s1(nonce)
            return FakeHTTPResp(json.dumps({'choices': [{'message': {'content': text}}]}).encode())
        self.sent.append({'stage': 2})
        return super().urlopen(req, timeout)

    def test_two_calls_repaired_outer_stage1_and_string_stage2(self):
        self.s1 = self.stage1_frame

        def reply(body):
            nonce = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
            req = {'nonce': nonce, 'lease_id': self.snap['lease_id'],
                   'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': self.snap['demand_source_sha256']}
            self.dec = decision_text(req)
            return ('{"thought":"t","action":"reply","args":' + json.dumps({'to': nonce, 'data': self.dec})
                    + ' Привет"}')
        self.reply = reply
        code, out = self.decide()
        self.assertEqual(code, 200)
        self.assertTrue(out['ok'])
        self.assertTrue(out['decision_available'], out)
        self.assertIsNone(out['query_error'])
        self.assertEqual([s['stage'] for s in self.sent if 'stage' in s], [1, 2])
        cap = bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(), now=self.now + 1,
                                       snapshot_dir=dt.SNAP)
        tr = cap['body']['trail']
        self.assertTrue(tr['stage1_frame']['partial_subdocument_used'])
        self.assertEqual(tr['stage1_frame']['original_sha256'], dt.sha256(tr['stage1_text']))
        self.assertTrue(tr['stage2_frame']['partial_subdocument_used'])
        self.assertEqual(cap['body']['response_text'], self.dec)
        self.assertEqual(tr['stage2_frame']['data_sha256'], dt.sha256(self.dec))

    def test_invalid_stage1_framing_is_not_no_demand(self):
        self.s1 = lambda n: ('{"action":"reply","action":"reply","args":{"to":"%s","data":{"server_nonce":"%s",'
                             '"queries":[]}}}' % (n, n))
        code, out = self.decide()
        self.assertTrue(out['ok'])
        self.assertFalse(out['decision_available'])
        self.assertEqual(out['query_error'], 'frame_duplicate_key')

    def test_actual_fixture_through_service(self):
        t, n = _fx(0)
        self.s1 = lambda nonce: t
        with patch.object(dt.secrets, 'token_hex', lambda k: n[3:]):
            code, out = self.decide()
        self.assertFalse(out['decision_available'])
        self.assertEqual(out['query_error'], 'query_post_not_in_fixed_source')   # framing accepted; ids not in fixture source
        cap = json.loads((dt.CAPTURES / (n + '.json')).read_bytes())
        self.assertEqual(cap['body']['trail']['stage1_frame']['kind'], 'reply')
        self.assertTrue(cap['body']['trail']['stage1_frame']['partial_subdocument_used'])


if __name__ == '__main__':
    unittest.main()
