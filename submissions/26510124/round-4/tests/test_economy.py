"""Synthetic observations only: no market, model, wallet or payment calls."""
from copy import deepcopy
import json
import tempfile
import unittest

from strategy.economy import current_product, storage_forecast, wallet_cash
from strategy.runtime import inventory_analysis, policy, role_context
from strategy.control import PolicyController
from test_operations import evidence, write_evidence


class EconomyTests(unittest.TestCase):
    def test_wallet_conversion_reserves_pending_transfers_and_gas(self):
        data = evidence(20000)
        data['cash'] = 999999999  # Obsolete board/off-chain balance is ignored.
        data['money'].update(balance_wei=7005, gas_reserve_wei=5, pending_outgoing_wei=700)
        self.assertEqual(wallet_cash(data), 900)
        data['money']['credit_wei'] = 0
        with self.assertRaises(ValueError):
            wallet_cash(data)
        data['money']['credit_wei'] = 7
        del data['money']['pending_outgoing_wei']
        with self.assertRaises(KeyError):
            wallet_cash(data)

    def test_grade_boundaries_and_no_double_downgrade(self):
        data = evidence(0)
        original = data['units'][0]
        for age, grade in ((172799, 'A'), (172800, 'B'), (345600, 'C'), (999999, 'C')):
            unit = dict(original, grade=grade, grade_observed_at=age)
            self.assertEqual(current_product(unit, data['rules'], age)['grade'], grade)
        stale = dict(original, grade_observed_at=172799)
        with self.assertRaises(ValueError):
            current_product(stale, data['rules'], 172799+121)
        with self.assertRaises(ValueError):
            current_product(dict(original, grade_observed_at=172800), data['rules'], 172800)
        with self.assertRaises(ValueError):
            current_product(original, data['rules'], 121)

    def test_storage_is_in_price_floor_and_restock_exposure(self):
        data = evidence(20000)
        data['units'][0]['storage_cost'] = 10
        data['units'].pop(1)  # The profitable SKU was sold; one replacement is permitted.
        data['catalog'] = {'b': {'kind': 'goods'}}
        data.update(storage_due_credits=100, forum_due_credits=20)
        data['money']['balance_wei'] = 7000
        result = inventory_analysis(data, policy()['shop'], 20000)
        self.assertEqual(result['cash_reserve'], 352)  # 40% of 1000 - 120
        self.assertEqual(result['storage_forecast_credits'], 1)
        self.assertEqual(result['max_new_stock_cost_credits'], 527)
        self.assertEqual(result['max_supply_total_credits'], 647)  # Includes the unpaid 120.
        self.assertEqual(storage_forecast([{'cost': 10000}], data['rules'], 3600), 50)
        self.assertEqual(storage_forecast([{'cost': 10000}], data['rules'], 86400), 1200)
        with tempfile.TemporaryDirectory() as tmp:
            write_evidence(tmp, data)
            ctx = json.loads(role_context(tmp, 'shop', 20000))
            self.assertEqual(ctx['calculated_terms'][0]['price_floor'], 121)

    def test_expired_food_or_missing_costs_never_get_actionable_terms(self):
        data = evidence(20000)
        unit = data['units'][0]
        unit.update(kind='food', expires_at=20000)
        with self.assertRaises(ValueError):
            current_product(unit, data['rules'], 20000)
        self.assertEqual(inventory_analysis(data, policy()['shop'], 20000)['status'], 'unavailable')
        unit.update(expires_at=20001)
        self.assertEqual(current_product(unit, data['rules'], 20000)['grade'], 'A')
        del unit['storage_cost']
        with tempfile.TemporaryDirectory() as tmp:
            write_evidence(tmp, data)
            self.assertEqual(json.loads(role_context(tmp, 'shop', 20000))['calculated_terms']['status'], 'unavailable')

    def test_old_profit_accounting_does_not_trigger_operations_model(self):
        data = evidence(20000)
        del data['operations_metrics']['accounting']
        with tempfile.TemporaryDirectory() as tmp:
            controller = PolicyController(tmp, policy())
            self.assertFalse(controller.prepare(data, 20000)['ready'])
            self.assertFalse(controller.path.exists())

    def test_buyer_is_bounded_by_own_wallet_and_live_conversion(self):
        from pathlib import Path
        data = evidence(20000)
        data.update(budget=10000, product={'list_price': 10000}, order={'kind': 'goods'})
        data['money']['balance_wei'] = 700
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state/buyer/evidence.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data))
            ctx = json.loads(role_context(tmp, 'buyer', 20000))
            self.assertEqual(ctx['calculated_terms']['total_spend_cap'], 90)
