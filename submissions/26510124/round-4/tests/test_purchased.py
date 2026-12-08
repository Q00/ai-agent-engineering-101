"""Synthetic accounting proofs; no network, keys, or real trade execution."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from strategy.runtime import read_evidence, evidence_diagnostics, role_context
from strategy.purchased import PRE_EXECUTION_BLOCK
from strategy.checkout_contract import POLICY_PREFIX, POLICY_REASONS
from test_launch import startup


class PurchasedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for d in ('state/shop', '.local', 'logs', 'tools'): (self.root / d).mkdir(parents=True)
        self.address, self.market = '0xshop', 'https://fixture.invalid'
        self.write('.local/shop-identity.json', {'wallet': self.address, 'market': self.market, 'shop': 'fixture'})
        (self.root / '.local/wallet-attempts.jsonl').write_text(json.dumps(
            {'id': 'a', 'state': 'started', 'tool': 'shop_purchase', 'request_id': 'request', 'at': 19980}) + '\n')
        (self.root / 'logs/react.jsonl').write_text('{"action":"shop_purchase"}\n')
        unit = {'unit': 'u1', 'sku': 'a', 'kind': 'food', 'cost': 100, 'supplied_at': 19200,
                'expires_at': 30000, 'grade': 'C'}
        quote = {'quote': 'q', 'total': 100, 'goods': 100, 'storage': 0, 'forum_fees': 0,
                 'pay': {'to': '0xmarket', 'wei': '1000', 'data': '0xab'}}
        self.purchase = {'request': {'request_id': 'request', 'status': 'confirmed', 'qty': 1,
            'sku': 'a', 'quote': 'q', 'tx_hash': '0xtx', 'quote_response': quote,
            'result': {'total': 100, 'units': [unit]}}}
        self.write('state/shop/purchases.json', self.purchase)
        tx = {'hash': '0xtx', 'blockHash': 'block', 'from': self.address, 'to': '0xmarket',
              'nonce': '0x0', 'value': hex(1000), 'input': '0xab'}
        receipt = {'transactionHash': '0xtx', 'blockHash': 'block', 'from': self.address,
                   'to': '0xmarket', 'status': '0x1', 'gasUsed': '0x2', 'effectiveGasPrice': '0xa'}
        self.data = startup()
        self.data.update(source=self.market, forum_due_credits=None, units=[{
            'id': 'u1', **{k:v for k,v in unit.items() if k!='unit'}, 'grade_observed_at': 20000,
            'storage_cost': None, 'available': True}])
        self.data['money'].update(credit_wei=10, balance_wei=98980, pending_outgoing_wei=None)
        self.data['service']['unresolved'] = [{'id': 'reconciliation', 'kind': 'tool_failure'}]
        self.raw = {'observed_at': 20000, 'restock_received_at': 20000, 'rpc_wallet': self.address,
            'rpc_balance': {'result': hex(98980)}, 'rpc_nonce_latest': {'result': '0x1'},
            'rpc_nonce_pending': {'result': '0x1'},
            'rpc_receipts': {'0xtx': {'transaction': {'result': tx}, 'receipt': {'result': receipt}}},
            'raw': {'inventory': {'round': 4, 'wallet': self.address, 'start': 10000,
                'bankruptcies': 0, 'injected': 0, 'units': [unit]},
                'chain': {'credit_wei': 10, 'market_address': '0xmarket'},
                'restock': {'round': 4, 'now': 19300, 'opens_at': 19500, 'closes_at': 19680, 'open': False}}}

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data))

    def result(self):
        self.write('state/shop/evidence.json', self.data)
        self.write('state/shop/evidence_raw.json', self.raw)
        return read_evidence(self.root, 'shop', 20010)

    def test_expired_unit_on_the_market_ledger_does_not_stop_reconciliation(self):
        # 2026-12-08: the first expiry left stock without a sale and blocked buying and selling for five hours.
        self.raw['raw']['inventory']['units'] = []; self.data['units'] = []
        self.assertNotIn('purchase_reconciliation', self.result())            # gone with no ledger row: still unexplained
        row = {'seq': 1, 'kind': 'expire', 'round': 4, 'data': {'shop': 'fixture', 'units': ['u1'], 'skus': ['a'], 'cost': 100}}
        self.raw['raw']['ledger'] = [dict(row, data=dict(row['data'], shop='another'))]
        self.assertNotIn('purchase_reconciliation', self.result())            # another shop's expiry explains nothing
        self.raw['raw']['ledger'] = [row]
        self.assertEqual(self.result()['purchase_reconciliation']['acquired_units'], 1)
        self.raw['raw']['ledger'] = [dict(row, data=dict(row['data'], units=['u1', 'never-bought']))]
        self.assertNotIn('purchase_reconciliation', self.result())            # an expiry of a unit we never bought

    def test_confirmed_purchase_clears_placeholder_without_inventing_forum_debt(self):
        data = self.result()
        self.assertEqual(data['purchase_reconciliation']['kind'], 'purchased-only-v1')
        self.assertEqual(data['purchase_reconciliation']['single_unit_purchase_gas_units'],[2])
        self.assertEqual(data['money']['pending_outgoing_wei'], 0)
        self.assertIsNone(data['forum_due_credits'])
        self.assertEqual(data['launch']['spent_credits'], 100)
        self.assertEqual(data['launch']['purchased_skus'], ['a'])
        self.assertEqual(data['units'][0]['supplied_at'], 19900)
        self.assertEqual(data['units'][0]['expires_at'], 30700)
        self.assertEqual(data['units'][0]['acquisition_overhead_credits'], 2)
        self.assertEqual(evidence_diagnostics(self.root, 'shop', 20010), [])
        terms = json.loads(role_context(self.root, 'shop', 20010))['calculated_terms']
        self.assertEqual(terms[0]['price_floor'], 103)  # cost100 + actual gas2 + conservative storage1
        self.assertIsNone(json.loads((self.root/'state/shop/evidence.json').read_text())['units'][0]['storage_cost'])

    def test_large_raw_ledger_does_not_disable_adapter(self):
        self.raw['raw']['ledger_padding'] = 'x' * 2_000_001
        self.assertIn('purchase_reconciliation', self.result())

    def test_old_grade_needs_a_read_not_another_tool_rewrite(self):
        self.result()
        issues = evidence_diagnostics(self.root, 'shop', 20301)   # buying tolerates 300 s
        self.assertTrue(issues)
        self.assertTrue(all(i.startswith('freshness:') for i in issues), issues)

    def test_uncertain_or_mismatched_finances_never_become_zero(self):
        original = deepcopy(self.raw)
        for mutate in (
            lambda r: r['rpc_nonce_pending'].update(result='0x2'),
            lambda r: r['rpc_nonce_latest'].update(error='RPC failed'),
            lambda r: r['rpc_balance'].update(result=hex(98981)),
            lambda r: r['rpc_receipts']['0xtx']['receipt']['result'].update(status='0x0'),
            lambda r: r['rpc_receipts']['0xtx']['transaction']['result'].update(nonce='0x1'),
            lambda r: r['rpc_receipts']['0xtx']['transaction']['result'].update(input='0xcd'),
            lambda r: r['raw']['inventory']['units'][0].update(cost=101),
        ):
            self.raw = deepcopy(original); mutate(self.raw)
            self.assertNotIn('purchase_reconciliation', self.result())
        self.raw = original
        self.data['service']['unresolved'].append({'id': 'owed', 'kind': 'refund_due'})
        self.assertNotIn('purchase_reconciliation', self.result())

    def test_first_checkout_or_unfinished_new_attempt_ends_bounded_proof(self):
        self.write('state/shop/reservations.json', {'u1': {'state': 'reserved'}})
        self.assertNotIn('purchase_reconciliation', self.result())
        (self.root/'state/shop/reservations.json').unlink()
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as f:
            f.write(json.dumps({'id': 'b', 'state': 'started', 'tool': 'shop_purchase',
                               'request_id': 'second', 'at': 19999})+'\n')
        self.assertNotIn('purchase_reconciliation', self.result())

    def append_action(self, action, observation):
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write(json.dumps({'action': action, 'observation': json.dumps(observation)})+'\n')

    def test_new_analyst_cycle_is_nonfinancial_but_does_not_hide_wallet_effects(self):
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write(json.dumps({'role':'analyst','action':'analyst_cycle',
                'result':{'status':'planned','skus':['a']}})+'\n')
        original=(self.root/'logs/react.jsonl').read_bytes()
        self.assertIn('purchase_reconciliation',self.result())
        self.assertEqual(evidence_diagnostics(self.root,'shop',20010),[])
        self.assertEqual((self.root/'logs/react.jsonl').read_bytes(),original)
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            stream.write(json.dumps({'id':'unmatched','state':'started','tool':'shop_purchase',
                                    'request_id':'unknown','at':20000})+'\n')
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_torn_log_line_is_passed_over_unless_it_names_a_wallet_tool(self):
        baseline=(self.root/'logs/react.jsonl').read_bytes()
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write('{"thought": "[harness] bounded customer{"action": "preparation_status", "state": {"checked_tools": {"shop_purchase": "purchase"}}, "role": "shop"}\n')
        self.assertIn('purchase_reconciliation',self.result())
        (self.root/'logs/react.jsonl').write_bytes(baseline)
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write('{"action": "stock_cycle", {"action": "shop_purchase", "args": {}}\n')
        self.assertNotIn('purchase_reconciliation',self.result())
        from strategy.purchased import last_stop
        why=last_stop[str(self.root.resolve())]
        self.assertIn('financial_names',why['check']); self.assertIsInstance(why['line'],int)
        (self.root/'logs/react.jsonl').write_bytes(baseline)
        self.assertIn('purchase_reconciliation',self.result())
        self.assertNotIn(str(self.root.resolve()),last_stop)

    def test_strategist_lookups_are_not_wallet_actions(self):
        with (self.root/'logs/react.jsonl').open('a') as stream:
            for action in ('analyst_search_catalog','analyst_market_sales','analyst_plan'):
                stream.write(json.dumps({'role':'analyst','action':action,'args':{'query':'연어'},'observation':'{}'})+'\n')
        self.assertIn('purchase_reconciliation',self.result())

    def test_wrong_role_and_unknown_cycle_still_require_reconciliation(self):
        baseline=(self.root/'logs/react.jsonl').read_bytes()
        for row in ({'role':'shop','action':'analyst_cycle'},
                    {'role':'shop','action':'analyst_search_catalog'},
                    {'role':'analyst','action':'unknown_financial_cycle'}):
            (self.root/'logs/react.jsonl').write_bytes(baseline)
            with (self.root/'logs/react.jsonl').open('a') as stream:
                stream.write(json.dumps(row)+'\n')
            self.assertNotIn('purchase_reconciliation',self.result())

    def test_plan_gate_denial_is_not_a_wallet_effect_and_tool_cannot_spoof_it(self):
        message='Inventory blocked: SKU/quantity outside Opus plan'
        self.append_action('shop_purchase',{'ok':False,'error':message})
        self.assertIn('purchase_reconciliation',self.result())
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            for state in ('started','no_wallet_effect'):
                stream.write(json.dumps({'id':'spoof','state':state,'tool':'shop_purchase',
                                        'request_id':'unknown','at':20000})+'\n')
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_pre_dispatch_denial_does_not_create_a_financial_incident(self):
        for action in ('shop_checkout', 'shop_purchase'):
            self.append_action(action, {'ok': False, 'error': PRE_EXECUTION_BLOCK})
        self.assertIn('purchase_reconciliation', self.result())
        self.assertEqual(evidence_diagnostics(self.root, 'shop', 20010), [])
        self.assertIsNone(self.result()['forum_due_credits'])  # Unknown fee stays unknown.

    def test_dispatched_tool_cannot_spoof_pre_dispatch_denial(self):
        self.append_action('shop_checkout', {'ok': False, 'error': PRE_EXECUTION_BLOCK})
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            for state in ('started', 'no_wallet_effect'):
                stream.write(json.dumps({'id': 'b', 'state': state, 'tool': 'shop_checkout',
                                         'request_id': None, 'at': 20000})+'\n')
        self.assertNotIn('purchase_reconciliation', self.result())

    def test_arbitrary_failed_checkout_and_reservations_stay_blocked(self):
        self.append_action('shop_checkout', {'ok': False, 'error': 'timeout'})
        self.assertNotIn('purchase_reconciliation', self.result())
        (self.root/'logs/react.jsonl').write_text('{"action":"shop_purchase"}\n')
        self.append_action('shop_checkout', {'ok': False, 'error': PRE_EXECUTION_BLOCK})
        self.write('state/shop/reservations.json', {'u1': {'state': 'reserving'}})
        self.assertNotIn('purchase_reconciliation', self.result())

    def test_exact_checkout_policy_rejections_are_not_wallet_attempts(self):
        for reason in POLICY_REASONS:
            self.append_action('shop_checkout', {'ok':False,'error':POLICY_PREFIX+reason})
        before=(self.root/'logs/react.jsonl').read_bytes()
        self.assertIn('purchase_reconciliation',self.result())
        self.assertEqual(evidence_diagnostics(self.root,'shop',20010),[])
        self.assertIsNone(self.result()['forum_due_credits'])
        self.assertEqual((self.root/'logs/react.jsonl').read_bytes(),before)

    def test_policy_rejection_text_cannot_hide_a_dispatched_wallet_tool(self):
        self.append_action('shop_checkout',{'ok':False,'error':POLICY_PREFIX+'Claim exceeds observed grade'})
        path=self.root/'.local/wallet-attempts.jsonl'
        with path.open('a') as stream:
            stream.write(json.dumps({'id':'rejected','state':'started','tool':'shop_checkout','request_id':None,'at':20000})+'\n')
        self.assertNotIn('purchase_reconciliation',self.result())
        with path.open('a') as stream:
            stream.write(json.dumps({'id':'rejected','state':'no_wallet_effect','tool':'shop_checkout','at':20001})+'\n')
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_unknown_or_wrapped_policy_error_is_not_a_pre_dispatch_proof(self):
        baseline=(self.root/'logs/react.jsonl').read_bytes()
        for action,value in (
            ('shop_checkout',{'ok':False,'error':POLICY_PREFIX+'timeout'}),
            ('shop_checkout',{'ok':True,'result':{'ok':False,'error':POLICY_PREFIX+'Claim exceeds observed grade'}}),
            ('shop_purchase',{'ok':False,'error':POLICY_PREFIX+'Claim exceeds observed grade'}),
        ):
            (self.root/'logs/react.jsonl').write_bytes(baseline)
            self.append_action(action,value)
            self.assertNotIn('purchase_reconciliation',self.result())
