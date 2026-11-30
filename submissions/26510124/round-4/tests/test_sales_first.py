"""Authorized sales-first strategy and pre-signing price guards (offline)."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from local_support import offline_context
from role_runtime import SharedToolbox, RoleToolbox
from strategy.runtime import inventory_analysis, policy, checkout_policy_problem, purchase_policy_problem
from strategy.demand import quote_candidates, observed_demand
from test_launch import startup
from test_operations import evidence, write_evidence


class SalesFirstTests(unittest.TestCase):
    def pilot(self):
        d = startup()
        d['money']['balance_wei'] = 5_000_000 * d['money']['credit_wei']
        d['launch'] = {'capital_credits': 5_000_000, 'acquired_units': 1,
                       'spent_credits': 2138, 'purchased_skus': ['seed']}
        d['sales'] = [{'sku': 'seed', 'status': 'settled', 'receipt_id': 'r1', 'at': 19990, 'net_profit': 10}]
        d['catalog']['seed'] = {'kind': 'food'}
        return d

    def analysis(self, d):
        a = inventory_analysis(d, policy()['shop'], 20000)
        self.assertEqual(a['status'], 'advisory', a)
        return a

    def test_first_sale_not_required_but_paid_order_does_not_prove_profitable_rebuy(self):
        for state in ('quoted', 'paid', 'pending'):
            d = self.pilot(); d['sales'][0]['status'] = state
            a = self.analysis(d)
            self.assertEqual(a['sales_first']['name'], 'pilot')
            self.assertFalse(a['sales_first']['settlement_verified'])
            self.assertEqual(a['max_supply_total_credits'], 147862)
            self.assertEqual([t['sku'] for t in a['targets'] if t['needed']], ['a', 'b', 'c'])
            self.assertFalse(any(t['needed'] for t in a['targets'] if t['basis'] == 'profitable_settlements'))

    def test_verified_sale_unlocks_small_cumulative_budget_and_one_unit_per_sku(self):
        a = self.analysis(self.pilot())
        self.assertEqual(a['sales_first']['name'], 'pilot')
        self.assertEqual(a['max_supply_total_credits'], 147862)
        self.assertTrue(all(t['needed'] <= 1 for t in a['targets']))
        ctx = {'inventory_analysis': a, 'workflow': {'restock_allowed': True}}
        self.assertIsNone(purchase_policy_problem({'sku': 'a', 'qty': 1, 'request_id': 'r'}, ctx))
        self.assertIsNotNone(purchase_policy_problem({'sku': 'a', 'qty': 2, 'request_id': 'r'}, ctx))
        d = self.pilot(); d['launch']['spent_credits'] = 150000
        for _ in range(2): self.assertEqual(self.analysis(d)['max_supply_total_credits'], 0)

    def test_held_skus_mode_caps_owned_stock_cost_instead_of_lifetime_spend(self):
        from strategy.sales_first import phase, exposure
        cfg = policy()['shop']; limits = cfg['sales_first']
        self.assertEqual(limits['max_held_cost_credits'], 300000)
        d = self.pilot(); d['launch']['spent_credits'] = 900000
        d['units'] = [{'id': 'u1', 'sku': 'seed', 'cost': 20000}, {'id': 'u2', 'sku': 'a', 'cost': 5000}]
        # Legacy mode: lifetime spending still exhausts the budget for good.
        self.assertEqual(phase(d, cfg, 20000)['remaining_spend_credits'], 0)
        self.assertNotIn('spend_basis', phase(d, cfg, 20000))
        d['validation_batch'] = {'enabled': True, 'mode': 'held-skus'}
        stage = phase(d, cfg, 20000)
        self.assertEqual(stage['spend_basis'], 'held_cost')
        self.assertEqual(stage['remaining_spend_credits'], 300000 - 25000)
        d['units'] = []   # A verified sale leaves inventory and frees its share.
        self.assertEqual(phase(d, cfg, 20000)['remaining_spend_credits'], 300000)
        d['units'] = [{'id': 'u', 'sku': 'seed', 'cost': 400000}]
        self.assertEqual(phase(d, cfg, 20000)['remaining_spend_credits'], 0)
        d['launch']['capital_credits'] = 1_000_000   # 10% of real capital stays an upper bound.
        d['units'] = []
        self.assertEqual(phase(d, cfg, 20000)['remaining_spend_credits'], 100000)
        for bad in ([{'id': 'u', 'sku': 'seed'}], [{'id': 'u', 'sku': 'seed', 'cost': 0}], None):
            d['units'] = bad
            with self.assertRaises((KeyError, ValueError, TypeError)): exposure(d, limits)

    def test_eight_distinct_limit_and_no_rebuy_without_profitable_settlement(self):
        d = self.pilot(); d['launch'].update(purchased_skus=['seed','a','b','old1','old2','old3','old4','old5'], acquired_units=8)
        a = self.analysis(d)
        self.assertEqual([t['sku'] for t in a['targets'] if t['needed']], ['seed'])
        d['sales'][0]['net_profit'] = 0
        self.assertFalse(any(t['needed'] for t in self.analysis(d)['targets']))
        d = self.pilot(); del d['launch']['purchased_skus']
        self.assertFalse(any(t['basis'] == 'pilot_observed_demand' for t in self.analysis(d)['targets']))

    def test_direct_demand_precedes_public_popularity(self):
        d = self.pilot()
        d['demand_signals'][0]['kind'] = 'public_sale'
        for i in range(10):
            d['demand_signals'].append(dict(d['demand_signals'][0], event_id=f'public-{i}'))
        t = [t for t in self.analysis(d)['targets'] if t['basis'] == 'pilot_observed_demand']
        self.assertEqual(t[0]['sku'], 'b')

    def food_pilot(self):
        d = self.pilot(); d['sales'] = []
        d['units'] = [{'id': 'snack-unit', 'sku': 'seed', 'kind': 'food', 'grade': 'C',
                       'grade_observed_at': 20000, 'cost': 2138, 'storage_cost': 0,
                       'available': True, 'supplied_at': 19900, 'expires_at': 400000}]
        d['catalog'] = {
            'rice': {'name': '햅쌀 5kg', 'kind': 'food', 'unit_cost_credits': 10000,
                     'shelf_seconds': 400000, 'expected_net_profit_credits': 3000},
            'eggs': {'name': '신선한 등급란 40구', 'kind': 'food', 'unit_cost_credits': 12000,
                     'shelf_seconds': 300000, 'expected_net_profit_credits': 2000},
            'other': {'name': '과자', 'kind': 'food', 'unit_cost_credits': 500,
                      'shelf_seconds': 400000, 'expected_net_profit_credits': 100}}
        d['demand_signals'] = [{'event_id': sku, 'sku': sku, 'kind': 'public_sale', 'at': 19995,
                               'source': 'https://fixture.invalid/api/ledger'} for sku in ('other', 'rice', 'eggs')]
        return d

    def test_snack_unsold_does_not_block_one_rice_and_one_egg_unit(self):
        d = self.food_pilot(); a = self.analysis(d)
        trials = [t for t in a['targets'] if t['needed']]
        self.assertEqual({t['sku'] for t in trials}, {'rice', 'eggs', 'other'})
        self.assertTrue(all(t['needed'] == 1 for t in trials))
        self.assertEqual(a['max_supply_total_credits'], 147862)
        self.assertEqual({t['sku'] for t in quote_candidates(d, 20000, policy()['shop'])[:2]}, {'rice', 'eggs'})
        for sku in ('rice', 'eggs'):
            self.assertIsNone(purchase_policy_problem({'sku': sku, 'qty': 1, 'request_id': sku},
                {'inventory_analysis': a, 'workflow': a['workflow']}))
        d['demand_signals'] = []
        self.assertFalse(any(t['needed'] for t in self.analysis(d)['targets']))

    def test_loss_expiry_unknown_history_and_actual_overbudget_quote_stay_blocked(self):
        d = self.food_pilot()
        d['catalog']['rice']['expected_net_profit_credits'] = -1
        d['catalog']['eggs']['shelf_seconds'] = 100
        self.assertFalse(any(t['sku'] in ('rice', 'eggs') and t['needed'] for t in self.analysis(d)['targets']))
        d = self.food_pilot(); d['launch']['purchased_skus'] = []
        self.assertFalse(any(t['needed'] for t in self.analysis(d)['targets']))
        d = self.food_pilot(); a = self.analysis(d)
        ctx = {'inventory_analysis': a, 'workflow': a['workflow'], 'purchase_handoff': {
            'quote': {'sku': 'rice', 'qty': 1, 'remaining_seconds': 60, 'evaluation_quote': 'q',
                      'response': {'quote': 'q', 'goods': 10000, 'total': 47863}}}}
        self.assertIsNotNone(purchase_policy_problem({'sku': 'rice', 'qty': 1, 'request_id': 'r'}, ctx))

    def test_public_ledger_cannot_drop_direct_requests_or_ignore_market_clock(self):
        with tempfile.TemporaryDirectory() as root:
            data = {'source': 'https://fixture.invalid', 'market_clock': {'local_minus_market_seconds': 742},
                    'demand_signals': [{'event_id': 'customer', 'sku': 'eggs', 'kind': 'customer_request',
                                       'at': 20000, 'source': 'https://fixture.invalid'}]}
            saved = {'raw': {'ledger': [{'seq': i, 'round': 4, 'kind': 'settle',
                     'ts': 19258, 'data': {'sku': 'rice'}} for i in range(300)]}}
            signals = observed_demand(root, saved, data)
            self.assertEqual(len(signals), 256)
            self.assertEqual(signals[0]['event_id'], 'customer')
            self.assertTrue(all(s['at'] == 20000 for s in signals))

    def test_checkout_price_grade_warranty_gate_before_tool_or_signer(self):
        with tempfile.TemporaryDirectory() as root:
            d = evidence(time.time()); write_evidence(root, d)
            shared = SharedToolbox(Path(root), offline_context())
            shared.tools['shop_checkout'] = {'perm': {'wallet': ['sign_jwt'], 'identity': ['shop']}}
            box = RoleToolbox(shared, 'shop')
            with patch.object(shared.safety, 'gate', return_value=None), \
                 patch.object(shared.safety, 'approval', return_value={'kind': 'checkout'}), \
                 patch.object(shared, 'call', return_value={'ok': True}) as call:
                args = {'unit_id': 'u1', 'sku': 'a', 'price': 109, 'order_id': 'o'}
                self.assertFalse(box.call('shop_checkout', args)['ok'])
                call.assert_not_called()
                self.assertTrue(box.call('shop_checkout', dict(args, price=110))['ok'])
                self.assertEqual(call.call_count, 1)
                for changes in ({'price': True}, {'warranty_hours': 72}, {'sku': 'other'}):
                    self.assertFalse(box.call('shop_checkout', {**args, 'price': 110, **changes})['ok'])
                self.assertEqual(call.call_count, 1)
