"""Offline initial strategy and recovery fixtures, not claims of market success."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_support import ROOT, offline_context
from role_runtime import MultiRoleMind, SharedToolbox
from strategy.runtime import inventory_analysis, policy, role_context
from strategy.control import PolicyController
from test_operations import evidence, write_evidence


def startup(now=20000):
    data = evidence(now)
    data.update(units=[], sales=[], launch={'capital_credits': 10000, 'acquired_units': 0, 'spent_credits': 0, 'purchased_skus': []},
                catalog={sku: {'kind': 'goods', 'unit_cost_credits': cost, 'expected_net_profit_credits': 10}
                         for sku, cost in [('a', 300), ('b', 400), ('c', 500)]},
                demand_signals=[{'event_id': sku, 'sku': sku, 'kind': 'customer_request', 'at': now,
                                 'source': 'https://fixture.invalid/observed-requests'} for sku in 'abc'])
    data['operations_metrics'].update(completed_tasks=0, settlements=0, net_profit=0)
    return data


class LaunchTests(unittest.TestCase):
    def analyze(self, data):
        result = inventory_analysis(data, policy()['shop'], 20000)
        self.assertEqual(result['status'], 'advisory', result)
        return result

    def test_small_pilot_can_start_before_any_settlement(self):
        result = self.analyze(startup())
        self.assertEqual([(t['sku'], t['needed']) for t in result['targets']], [('a', 1), ('b', 1)])
        self.assertEqual(result['max_supply_total_credits'], 1000)
        self.assertEqual(result['max_new_stock_cost_credits'], 1000)
        self.assertEqual(result['max_units_per_run'], 2)
        self.assertEqual(result['cash_reserve'], 4000)
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(PolicyController(root, policy()).prepare(startup(), 20000)['ready'])

    def test_lifetime_limits_survive_selling_stock_and_restart(self):
        data = startup()
        data['launch'].update(acquired_units=2, spent_credits=700)
        with tempfile.TemporaryDirectory() as root:
            write_evidence(root, data)
            for _ in range(2):
                result = json.loads(role_context(root, 'shop', 20000))['inventory_analysis']
                self.assertEqual(result['initial_stock']['remaining_units'], 0)
                self.assertEqual(result['targets'], [])
                self.assertEqual(result['max_new_stock_cost_credits'], 0)
        data['launch'].update(acquired_units=1, spent_credits=900)
        self.assertEqual(self.analyze(data)['targets'], [])  # No unit affordable in remaining 100.

    def test_missing_or_stale_demand_and_loss_estimates_do_not_seed_stock(self):
        for change in ('empty', 'stale', 'loss', 'duplicate'):
            data = startup()
            if change == 'empty': data['demand_signals'] = []
            elif change == 'stale':
                for row in data['demand_signals']: row['at'] = 0
            elif change == 'loss':
                for row in data['catalog'].values(): row['expected_net_profit_credits'] = -1
            else: data['demand_signals'] = [data['demand_signals'][0]] * 5
            result = self.analyze(data)
            self.assertEqual(len(result['targets']), 1 if change == 'duplicate' else 0)
        data = startup(); del data['launch']
        self.assertEqual(inventory_analysis(data, policy()['shop'], 20000)['status'], 'unavailable')

    def test_unresolved_payments_refunds_and_tool_failures_block_new_stock(self):
        for kind in ('paid_unsettled', 'refund_due', 'uncertain_payment', 'tool_failure'):
            data = startup()
            data['service']['unresolved'] = [{'id': 'fixture-incident', 'kind': kind}]
            result = self.analyze(data)
            self.assertEqual(result['workflow']['phase'], 'recover')
            self.assertFalse(result['workflow']['requires_sales_history'])
            self.assertEqual(result['max_supply_total_credits'], 0)
            self.assertTrue(all(t['needed'] == 0 for t in result['targets']))
        for service in (None, {'checked_at': 19000, 'unresolved': []}):
            data = startup(); data['service'] = service
            result = self.analyze(data)
            self.assertEqual(result['workflow']['phase'], 'discover')
            self.assertEqual(result['max_new_stock_cost_credits'], 0)

    def test_replenishment_requires_positive_profit_and_counts_reserved_stock(self):
        data = evidence(20000)
        data['sales'][0]['net_profit'] = -1
        result = self.analyze(data)
        self.assertTrue(all(t['needed'] == 0 for t in result['targets']))
        data['sales'][0]['net_profit'] = 10
        sold = data['units'].pop(1)
        data['catalog'] = {'b': {'kind': 'goods'}}
        self.assertEqual(next(t for t in self.analyze(data)['targets'] if t['sku'] == 'b')['needed'], 1)
        reserved = dict(sold, id='reserved', available=False)
        data['units'].append(reserved)
        self.assertEqual(next(t for t in self.analyze(data)['targets'] if t['sku'] == 'b')['needed'], 0)

    def test_pricing_model_waits_for_recovery_even_with_enough_sales(self):
        data = evidence(20000)
        data['service']['unresolved'] = [{'id': 'paid-order', 'kind': 'paid_unsettled'}]
        with tempfile.TemporaryDirectory() as root:
            controller = PolicyController(root, policy())
            self.assertFalse(controller.prepare(data, 20000)['ready'])
            self.assertFalse(controller.path.exists())
            data['service']['unresolved'] = []
            ready = controller.prepare(data, 20000)
            self.assertTrue(ready['ready'])
            proposal = {'base_version': ready['version'], 'evidence_id': ready['evidence_id'],
                        'changes': {'opening_adjust_bps': {'a': -100}}}
            # Snapshot has aged beyond reconciliation freshness while a model reasoned.
            self.assertEqual(controller.apply(proposal, data, 20301)['status'], 'rejected')

    def test_launch_quote_budget_includes_unpaid_charges_and_food_is_limited(self):
        data = startup(); data.update(storage_due_credits=200, forum_due_credits=100)
        result = self.analyze(data)
        self.assertEqual(result['max_supply_total_credits'], 1000)
        self.assertEqual(result['max_new_stock_cost_credits'], 700)
        self.assertLessEqual(sum(t['unit_cost_credits'] for t in result['targets']), 700)
        data['catalog']['a'].update(kind='food', shelf_seconds=100)
        self.assertNotIn('a', [t['sku'] for t in self.analyze(data)['targets']])
        data = startup()
        data['demand_signals'] = data['demand_signals'][:2]
        for sku in 'ab':
            data['catalog'][sku].update(kind='food', shelf_seconds=259200, unit_cost_credits=60)
        self.assertEqual(len(self.analyze(data)['targets']), 2)  # Small pilot uses its total budget, not 10% of it.

    def test_shop_repairs_a_failed_forge_before_any_sale_without_operations_call(self):
        tool = {'name': 'shop_launch_fixture', 'description': 'offline repair fixture', 'permission': {},
                'logic': 'def run(args, kit): return False',
                'test': 'def test(run, kit): assert run({}, kit) is True'}
        fixed = dict(tool, logic='def run(args, kit): return True')
        class ScriptedModel:
            def __init__(self, agent, root):
                self.calls = 0
                self.actions = [('forge_tool', tool), ('forge_tool', fixed), ('sleep', {'seconds': 30})]
            def complete(self, messages, **kwargs):
                self.calls += 1
                action, args = self.actions.pop(0)
                return json.dumps({'thought': 'scripted offline repair, not a live model', 'action': action, 'args': args})
        with tempfile.TemporaryDirectory(dir=ROOT / '.local') as tmp:
            root = Path(tmp)
            data = startup()
            data['service']['unresolved'] = [{'id': 'forge-failure', 'kind': 'tool_failure'}]
            write_evidence(root, data)
            ctx = offline_context(); ctx['addresses'] = {'shop': 'fixture-only'}
            agent = json.loads((ROOT / 'agent.json').read_text()); agent['max_steps'] = 3
            shared = SharedToolbox(root, ctx)
            mind = MultiRoleMind(root, agent, None, shared, ctx, ['shop'], model_factory=ScriptedModel)
            self.assertEqual(set(mind.minds), {'shop','inventory','analyst','marketing','debugger','market','stock'})
            with patch('role_runtime.time.time', return_value=20000):
                mind.minds['analyst'].run_once([])
                mind.minds['shop'].run_once([])
            self.assertEqual(mind.minds['analyst'].raw_model.calls, 0)
            self.assertEqual(mind.minds['shop'].raw_model.calls, 3)
            self.assertIn('shop_launch_fixture', shared.tools)
            records = [json.loads(line) for line in (root / 'logs/forge.jsonl').read_text().splitlines()]
            self.assertEqual([row['passed'] for row in records], [False, True])
