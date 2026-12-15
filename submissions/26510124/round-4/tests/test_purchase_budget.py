from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from strategy.runtime import purchase_policy_problem
from test_tool_safety import tool, PAYMENT
from tool_safety import ToolSafety
from role_runtime import BudgetedSigner, kit


class PurchaseBudgetTests(unittest.TestCase):
    def test_actual_signer_rejects_over_budget_transfer_even_if_tool_ignores_policy(self):
        # Use real capability admission/do(), with no HTTP server or real key/RPC.
        signer = object.__new__(kit.Signer)
        signer.keys, signer.caps, signer.url = {'shop': object()}, {}, 'http://fixture.invalid'
        restricted = BudgetedSigner(signer, 100)
        cap = restricted.grant('shop_purchase', {'wallet': ['pay'], 'identity': ['shop'], 'pay_limit': 1000}, 30)
        request = {'cap': cap, 'op': 'pay', 'role': 'shop', 'wei': 101 * kit.maroo.CREDIT_WEI,
                   'to': 'fixture', 'testing': False}
        with patch.object(kit.maroo, 'pay', return_value='fake-tx') as pay:
            with self.assertRaises(PermissionError): signer.do(request)
            pay.assert_not_called()
            request['wei'] = 100 * kit.maroo.CREDIT_WEI
            self.assertEqual(signer.do(request), 'fake-tx')
            pay.assert_called_once()
        self.assertEqual(len(restricted.revoke(cap)), 1)
        self.assertNotIn(cap, signer.caps)
        with self.assertRaises(ValueError): BudgetedSigner(signer, 0).grant('x', {}, 30)

    def test_old_wrong_nesting_or_ignored_budget_fails_actual_run_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            safety = ToolSafety(tmp)
            candidate = tool('purchase')
            self.assertTrue(safety.verify(candidate)['passed'])
            for logic in (PAYMENT, PAYMENT.replace("    p = Path('state/shop/intent.json')", """    cap = args.get('_shop_policy', {}).get('max_new_stock_cost_credits')
    if isinstance(cap, int) and cap <= 0: return {'status': 'rejected'}
    p = Path('state/shop/intent.json')""")):
                report = safety.verify(dict(candidate, logic=logic))
                self.assertFalse(report['passed'])
                self.assertTrue(all(not c['passed'] for c in report['cases'] if c['case'].endswith('budget')))

    def test_missing_zero_wrong_type_qty_and_unsupported_sku_fail_before_launch(self):
        context = {'workflow': {'restock_allowed': True}, 'inventory_analysis': {
            'status': 'advisory', 'max_new_stock_cost_credits': 100,
            'max_supply_total_credits': 120, 'max_units_per_run': 2,
            'targets': [{'sku': 'a', 'needed': 1}]}}
        args = {'sku': 'a', 'qty': 1, 'request_id': 'real-request'}
        self.assertIsNone(purchase_policy_problem(args, context))
        for field in ('max_new_stock_cost_credits', 'max_supply_total_credits'):
            for value in (None, True, 0, -1, '100'):
                bad = deepcopy(context); bad['inventory_analysis'][field] = value
                self.assertIsNotNone(purchase_policy_problem(args, bad))
        for bad in (dict(args, qty=2), dict(args, qty=True), dict(args, sku='b'), dict(args, request_id='')):
            self.assertIsNotNone(purchase_policy_problem(bad, context))

    def test_legacy_purchase_approval_is_invalidated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); folder = root / 'tools/shop_purchase'; folder.mkdir(parents=True)
            for name in ('logic.py', 'permission.yml', 'test.py'): (folder / name).write_text('fixture')
            entry = {'dir': folder}
            safety = ToolSafety(root)
            report = safety.verify(tool('purchase'))
            safety.approve('shop_purchase', entry, report)
            self.assertIsNotNone(safety.approval('shop_purchase', entry))
            report.pop('purchase_policy_schema')
            safety.approve('shop_purchase', entry, report)
            self.assertIsNone(safety.approval('shop_purchase', entry))


if __name__ == '__main__': unittest.main()
