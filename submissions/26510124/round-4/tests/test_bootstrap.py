"""First-trade proof is a local validation path, never a substitute for RPC reads."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_support import offline_context
from role_runtime import SharedToolbox, RoleToolbox, BaseToolbox, AuditedSigner, kit
from strategy.runtime import read_evidence, evidence_diagnostics, inventory_analysis, policy
from strategy.demand import record_request, quote_candidates
from tool_safety import ToolSafety
from test_launch import startup
from test_tool_safety import tool


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / 'state/shop'; self.state.mkdir(parents=True)
        (self.root / '.local').mkdir(); (self.root / 'logs').mkdir(); (self.root / 'tools').mkdir()
        self.address = '0x' + '1'*40
        (self.root / '.local/shop-identity.json').write_text(json.dumps({'wallet': self.address, 'market': 'https://fixture.invalid', 'shop': 'fixture-shop'}))
        (self.root / 'logs/react.jsonl').write_text('{"action":"forge_tool"}\n{"action":"sleep"}\n')
        self.data = startup(20000)
        self.data.update(source='https://fixture.invalid', catalog={}, demand_signals=[], forum_due_credits=None)
        self.data['money'].update(balance_wei=10000*10**15, credit_wei=10**15, pending_outgoing_wei=None)
        self.data['launch'].update(acquired_units=None, spent_credits=None)
        self.data['service'] = {'checked_at': 20000, 'unresolved': [{'id': 'reconciliation', 'kind': 'tool_failure'}]}
        self.raw = {'observed_at': 20000, 'rpc_wallet': self.address,
            'rpc_nonce_latest': {'result': '0x0'}, 'rpc_nonce_pending': {'result': '0x0'},
            'raw': {'chain': {'credit_wei': 10**15}, 'inventory': {'round': 4, 'wallet': self.address,
                'start': 10000, 'balance': 10000, 'units': [], 'bankruptcies': 0, 'injected': 0},
                'catalog': [{'sku': 'a', 'kind': 'goods', 'name': 'fixture product', 'list_price': 500}],
                'restock': {'round': 4, 'opens_at': 19990, 'closes_at': 20170}}}
        self.write()

    def write(self):
        (self.state / 'evidence.json').write_text(json.dumps(self.data))
        (self.state / 'evidence_raw.json').write_text(json.dumps(self.raw))

    def test_unused_wallet_proof_supplies_counters_but_never_invents_forum_debt(self):
        result = read_evidence(self.root, 'shop', 20000)
        self.assertEqual(result['bootstrap']['kind'], 'first-trade-v1')
        self.assertEqual(result['launch']['acquired_units'], 0)
        self.assertEqual(result['money']['pending_outgoing_wei'], 0)
        self.assertIsNone(result['forum_due_credits'])
        self.assertEqual(result['service']['unresolved'], [])
        self.assertEqual(evidence_diagnostics(self.root, 'shop', 20000), [])
        analysis = inventory_analysis(result, policy()['shop'], 20000)
        self.assertEqual(analysis['status'], 'advisory')
        self.assertTrue(analysis['forum_charges_require_quote'])
        self.assertEqual(analysis['max_supply_total_credits'], 0, 'no demand is not permission to buy')
        self.assertIsNone(json.loads((self.state / 'evidence.json').read_text())['launch']['acquired_units'])

    def test_empty_inventory_time_requires_raw_read_and_independent_accounting(self):
        from observation_refresh import observation_age
        self.data['errors']=[]
        self.data['inventory_observed_at']=20090  # Normalized-only claims are discarded.
        self.write()
        self.assertNotIn('inventory_observed_at',read_evidence(self.root,'shop',20091))
        self.raw['inventory_observed_at']=20090;self.write()
        before=(self.state/'evidence.json').read_bytes()
        out=read_evidence(self.root,'shop',20091)
        self.assertEqual(out['inventory_observed_at'],20090)
        self.assertEqual(out['observed_at'],20000)
        self.assertEqual(observation_age(out,20091),1)
        self.assertEqual((self.state/'evidence.json').read_bytes(),before)
        self.raw['rpc_nonce_pending']={'result':'0x1'};self.write()
        self.assertNotIn('inventory_observed_at',read_evidence(self.root,'shop',20091))

    def test_nonzero_unknown_wrong_wallet_or_inconsistent_balance_never_becomes_zero(self):
        original = deepcopy(self.raw)
        changes = [('rpc_nonce_latest', {'result': '0x1'}), ('rpc_nonce_pending', {'result': '0x1'}),
                   ('rpc_nonce_latest', {'error': 'unavailable'}), ('rpc_nonce_latest', {'result': None}),
                   ('rpc_wallet', '0x'+'2'*40)]
        for key, value in changes:
            self.raw = deepcopy(original); self.raw[key] = value; self.write()
            result = read_evidence(self.root, 'shop', 20000)
            self.assertNotIn('bootstrap', result, (key, value))
            self.assertIsNone(result['launch']['acquired_units'])
        self.raw = original; self.data['money']['balance_wei'] += 1; self.write()
        self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))

    def test_local_obligation_historical_wallet_call_and_started_attempt_disable_bootstrap(self):
        for path, value in [('state/shop/purchases.json', '{"q":{"status":"paying"}}'),
                            ('state/shop/reservations.json', '{"unit":"order"}'),
                            ('.local/wallet-attempts.jsonl', '{"state":"started"}\n')]:
            p = self.root / path; p.write_text(value)
            self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))
            p.unlink()
        with (self.root / 'logs/react.jsonl').open('a') as stream: stream.write('{"action":"shop_purchase"}\n')
        self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))

    def test_real_incident_is_not_cleared_and_stale_proof_cannot_enable_trade(self):
        self.data['service']['unresolved'].append({'id': 'paid-order', 'kind': 'paid_unsettled'}); self.write()
        self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))
        self.data['service']['unresolved'].pop(); self.write()
        old = read_evidence(self.root, 'shop', 20301)
        self.assertFalse(inventory_analysis(old, policy()['shop'], 20301)['status'] == 'advisory')
        self.assertIsNone(read_evidence(self.root, 'shop', 20901))

    def test_empty_inventory_request_then_quote_estimate_becomes_bounded_target(self):
        event = kit.Event('a2a', 'fixture-customer', 'I want a', {'acceptable': ['a']})
        with patch('strategy.demand.time.time', return_value=20000):
            record_request(self.root, event, 'https://shop.fixture.invalid')
        result = read_evidence(self.root, 'shop', 20000)
        self.assertIn('a', result['catalog'])
        candidates = quote_candidates(result, 20000)
        self.assertEqual([r['sku'] for r in candidates], ['a'])
        self.assertFalse(candidates[0]['payment_authorized'])
        self.assertEqual(inventory_analysis(result, policy()['shop'], 20000)['targets'], [])
        # These values are supplied by a forged quote/evaluation tool, not inferred
        # from list_price or fabricated by the local adapter.
        self.data['catalog']['a'] = {'kind': 'goods', 'unit_cost_credits': 300, 'expected_net_profit_credits': 10}
        self.write(); result = read_evidence(self.root, 'shop', 20000)
        analysis = inventory_analysis(result, policy()['shop'], 20000)
        self.assertEqual([(t['sku'], t['needed']) for t in analysis['targets']], [('a', 1)])
        self.assertLessEqual(analysis['max_supply_total_credits'], 1000)

    def test_recent_real_settlement_is_demand_but_category_metadata_and_sealed_rows_are_not(self):
        self.raw['raw']['ledger'] = [
            {'seq': 1, 'round': 4, 'kind': 'settle', 'ts': 20000, 'data': {'sku': 'a'}},
            {'seq': 2, 'round': 4, 'kind': 'settle', 'ts': 20000, 'data': {'sku': 'b', 'sealed': 'hash'}}]
        self.raw['raw']['demand'] = [{'category': 'goods', 'skus': ['c']}]; self.write()
        result = read_evidence(self.root, 'shop', 20000)
        self.assertEqual([r['sku'] for r in result['demand_signals']], ['a'])
        self.assertEqual([r['sku'] for r in quote_candidates(result, 20000)], ['a'])

    def test_legacy_purchase_revalidation_precedes_reader_repairs(self):
        self.raw.pop('rpc_nonce_latest'); self.write()
        shared = SharedToolbox(self.root, offline_context())
        shared.forge(tool('purchase'))  # registered but no new approval
        status = shared.safety.status(shared.tools, now=20000)
        self.assertEqual(status['stage'], 'verify_tools')
        self.assertFalse(status['new_trades_allowed'])

    def test_real_forge_admission_can_reach_ready_with_verified_bootstrap(self):
        from test_tool_recovery import tool as api_fixture
        cards = {'cards': {'wholesale': {'skills': [{'id': 'inventory', 'http': {
            'method': 'GET', 'url': 'https://fixture.invalid/api/inventory', 'auth': 'none'}}]}}}
        (self.state / 'cards.json').write_text(json.dumps(cards))
        ctx = offline_context(); ctx['addresses']['shop'] = self.address; ctx['market'] = 'https://fixture.invalid'
        shared = SharedToolbox(self.root, ctx); shop = RoleToolbox(shared, 'shop')
        for kind in ('checkout', 'purchase', 'refund'):
            result = (RoleToolbox(shared,'inventory') if kind=='purchase' else shop).forge(api_fixture(kind))
            self.assertEqual(result['test'], 'passed', result)
        status = shared.safety.status(shared.tools, now=20000)
        self.assertEqual(status['stage'], 'ready', status)
        self.assertEqual(status['missing'], [])
        self.assertFalse(status['market_success_verified'])
        self.raw['rpc_nonce_pending'] = {'result': '0x1'}; self.write()
        self.assertFalse(shared.safety.status(shared.tools, now=20000)['new_trades_allowed'])

    def test_wallet_attempt_is_recorded_before_execution_even_if_process_crashes(self):
        ctx = offline_context(); ctx['addresses']['shop'] = self.address; ctx['market'] = 'https://fixture.invalid'
        shared = SharedToolbox(self.root, ctx)
        shared.forge(tool('refund'))
        with patch.object(BaseToolbox, 'run', side_effect=TimeoutError('fixture process crash')):
            with self.assertRaises(TimeoutError): shared.run('shop_refund', 'call', args={})
        self.assertTrue((self.root / '.local/wallet-attempts.jsonl').stat().st_size)
        self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))

    def audited_signer(self):
        # No HTTP listener or real key/network is needed for capability accounting.
        signer = AuditedSigner.__new__(AuditedSigner)
        signer.audit_lock = threading.RLock()
        signer.caps = {}; signer.keys = {'shop': object()}; signer.url = 'http://offline.invalid'
        return signer

    def test_closed_window_without_signer_use_can_retry_but_payment_timeout_cannot(self):
        ctx = offline_context(); ctx['addresses']['shop'] = self.address; ctx['market'] = 'https://fixture.invalid'
        ctx['signer'] = self.audited_signer()
        shared = SharedToolbox(self.root, ctx); shared.forge(tool('refund'))
        attempt_payment = False
        def simulated_call(box, name, mode, args=None, d=None):
            signer = box.ctx['signer']
            cap = signer.grant(name, {'wallet': ['pay'], 'identity': ['shop']}, 5)
            try:
                if attempt_payment:
                    with patch.object(kit.maroo, 'pay', side_effect=TimeoutError('after broadcast')):
                        ctx['signer'].do({'cap': cap, 'op': 'pay', 'role': 'shop', 'wei': 1, 'to': self.address})
                return {'ok': True, 'result': {'status': 'closed', 'http_status': 429}}
            finally:
                signer.revoke(cap)
        with patch.object(BaseToolbox, 'run', simulated_call):
            shared.run('shop_refund', 'call', args={})
            with (self.root / 'logs/react.jsonl').open('a') as stream:
                stream.write(json.dumps({'action': 'shop_refund', 'ts': int(time.time())}) + '\n')
            self.assertIn('bootstrap', read_evidence(self.root, 'shop', 20000))
            attempt_payment = True
            with self.assertRaises(TimeoutError): shared.run('shop_refund', 'call', args={})
        self.assertNotIn('bootstrap', read_evidence(self.root, 'shop', 20000))

    def test_audited_revocation_waits_for_inflight_signer_operation(self):
        signer = self.audited_signer()
        cap = signer.grant('shop_purchase', {'wallet': ['pay'], 'identity': ['shop']}, 5)
        entered, release, revoked = threading.Event(), threading.Event(), threading.Event()
        def delayed_pay(*args):
            entered.set(); release.wait(2)
            return '0x'+'1'*64
        result = []
        def revoke():
            result.append(signer.revoke_audited(cap)); revoked.set()
        with patch.object(kit.maroo, 'pay', delayed_pay):
            call = threading.Thread(target=lambda: signer.do({'cap': cap, 'op': 'pay', 'role': 'shop', 'wei': 1, 'to': self.address}))
            call.start(); self.assertTrue(entered.wait(1))
            finish = threading.Thread(target=revoke); finish.start()
            self.assertFalse(revoked.wait(.05))
            release.set(); call.join(2); finish.join(2)
        self.assertEqual(result[0][1], 1)
        self.assertEqual(len(result[0][0]), 1)
        with self.assertRaises(PermissionError): signer.do({'cap': cap, 'op': 'pay'})

    def test_one_request_can_quote_an_alternative_without_buying_both(self):
        self.raw['raw']['catalog'].append({'sku': 'b', 'kind': 'goods', 'list_price': 600})
        self.data['demand_signals'] = [{'event_id': 'same-request', 'sku': sku,
            'at': 20000, 'kind': 'customer_request', 'source': 'https://fixture.invalid'} for sku in ['a', 'b']]
        self.data['catalog']['b'] = {'kind': 'goods', 'unit_cost_credits': 300, 'expected_net_profit_credits': 10}
        self.write(); result = read_evidence(self.root, 'shop', 20000)
        analysis = inventory_analysis(result, policy()['shop'], 20000)
        self.assertEqual([t['sku'] for t in analysis['targets']], ['b'])


if __name__ == '__main__': unittest.main()
