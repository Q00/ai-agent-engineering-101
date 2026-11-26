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

    def test_signed_or_paid_order_does_not_unlock_expansion(self):
        for state in ('quoted', 'paid', 'pending'):
            d = self.pilot(); d['sales'][0]['status'] = state
            a = self.analysis(d)
            self.assertEqual(a['sales_first']['name'], 'sell_first')
            self.assertEqual(a['max_supply_total_credits'], 0)
            self.assertTrue(all(t['needed'] == 0 for t in a['targets']))

    def test_verified_sale_unlocks_small_cumulative_budget_and_one_unit_per_sku(self):
        a = self.analysis(self.pilot())
        self.assertEqual(a['sales_first']['name'], 'pilot')
        self.assertEqual(a['max_supply_total_credits'], 47862)
        self.assertTrue(all(t['needed'] <= 1 for t in a['targets']))
        ctx = {'inventory_analysis': a, 'workflow': {'restock_allowed': True}}
        self.assertIsNone(purchase_policy_problem({'sku': 'a', 'qty': 1, 'request_id': 'r'}, ctx))
        self.assertIsNotNone(purchase_policy_problem({'sku': 'a', 'qty': 2, 'request_id': 'r'}, ctx))
        d = self.pilot(); d['launch']['spent_credits'] = 50000
        for _ in range(2): self.assertEqual(self.analysis(d)['max_supply_total_credits'], 0)

    def test_five_distinct_limit_and_no_rebuy_without_profitable_settlement(self):
        d = self.pilot(); d['launch']['purchased_skus'] = ['seed','a','b','c','d']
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
