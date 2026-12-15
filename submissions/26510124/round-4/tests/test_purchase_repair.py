import threading
"""Regression: a blocked trader must still forge offline, without spending funds."""
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from purchase_fixtures import SUITE, expand_suite, purchase_cases
from purchase_repair import PurchaseRepair, feedback, remember_resolution, resolution, current_notes
from role_runtime import PolicyModel, SharedToolbox, RoleToolbox, kit
from local_support import offline_context
from tool_safety import ToolSafety
from test_tool_safety import tool


class Model:
    health = {'state': 'ok'}

    def __init__(self, action='forge_tool'):
        self.action, self.calls = action, []

    def complete(self, messages, **kwargs):
        self.calls.append(messages)
        return json.dumps({'thought': 'synthetic decision only', 'action': self.action,
                           'args': {'name': 'shop_purchase', 'safety': {'kind': 'purchase', 'suite': SUITE}}})


class PurchaseRepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.session = PurchaseRepair(self.root)
        self.box = SimpleNamespace(shared=SimpleNamespace(ctx={'market': 'https://fixture.invalid'}),
                                   tools={'shop_purchase': {'dir': self.root/'tools/shop_purchase'}},
                                   read=lambda name: {'logic.py': 'existing-generated-code'})
        self.messages = [{'role': 'system', 'content': kit.WORLD},
                         {'role': 'user', 'content': 'OLD REFUSAL LOOP; window closed, budget zero'}]
        self.cards = [{'entity': 'wholesale', 'method': 'POST', 'path': '/api/supply', 'auth': 'shop token'}]
        self.addCleanup(patch.stopall)
        patch('purchase_repair.card_contracts', return_value=self.cards).start()

    def test_closed_window_and_old_refusal_do_not_prevent_model_authored_forge(self):
        model = Model()
        result = json.loads(self.session.complete(model, self.messages, self.box))
        self.assertEqual(result['action'], 'forge_tool')
        prompt = model.calls[0]
        self.assertEqual(prompt[0], self.messages[0], 'market desk WORLD prefix must remain original')
        self.assertNotIn('OLD REFUSAL LOOP', str(prompt))
        self.assertIn('does NOT forbid forge_tool', prompt[1]['content'])
        self.assertIn('existing-generated-code', prompt[1]['content'])
        self.assertFalse((self.root/'tools').exists(), 'repair session does not install its own tools')

    def test_refusal_or_payment_is_not_executed_and_limit_survives_restart(self):
        model = Model('shop_purchase')
        with patch('purchase_repair.time.time', return_value=100):
            for _ in range(3):
                result = json.loads(PurchaseRepair(self.root).complete(model, self.messages, self.box))
                self.assertEqual(result['action'], 'sleep')
            result = json.loads(PurchaseRepair(self.root).complete(model, self.messages, self.box))
        self.assertEqual(len(model.calls), 3)
        self.assertIn('budget reached', result['thought'])
        self.assertEqual(json.loads((self.root/'.local/purchase-repair-result.json').read_text())['test'], 'not_run')

    def test_actual_test_feedback_is_given_to_next_repair_without_old_chat(self):
        feedback(self.root, 'shop_purchase', {'test': 'failed', 'safety': {'detail': 'wrong data hash'}})
        model = Model()
        self.session.complete(model, self.messages, self.box)
        self.assertIn('wrong data hash', model.calls[0][-1]['content'])

    def test_desk_cooldown_does_not_consume_repair_attempt(self):
        model = Model()
        model.health = {'retry_after': 200}
        with patch('purchase_repair.time.time', return_value=100):
            self.assertEqual(json.loads(self.session.complete(model, self.messages, self.box))['action'], 'sleep')
        self.assertFalse(self.session.path.exists())
        self.assertEqual(model.calls, [])

    def test_corrupt_counter_fails_closed_and_missing_cards_returns_to_discovery(self):
        self.session.path.parent.mkdir(parents=True)
        self.session.path.write_text('invalid')
        model = Model()
        self.assertEqual(json.loads(self.session.complete(model, self.messages, self.box))['action'], 'sleep')
        self.assertEqual(model.calls, [])
        self.session.path.unlink()
        with patch('purchase_repair.card_contracts', return_value=[]):
            self.assertIsNone(self.session.complete(model, self.messages, self.box))
        self.assertEqual(model.calls, [])

    def test_pending_customer_keeps_normal_policy_path(self):
        state = {'missing': ['purchase'], 'stage': 'verify_tools', 'repair_budget': {}}
        shared = SimpleNamespace(execution_lock=threading.RLock(),safety=SimpleNamespace(status=lambda tools,**kwargs: dict(state)),
                                 evidence_guard=SimpleNamespace(installed=lambda tool:None), safety_failure=None, ctx={'market': 'https://fixture.invalid'},
                                 repair_budget=SimpleNamespace(status=lambda: {'backoff': False}))
        box = SimpleNamespace(shared=shared, tools={'shop_purchase': {'perm': {'wallet': ['pay']}}})
        shared.tools = box.tools
        model = Model('reply')
        policy = PolicyModel(model, self.root, 'shop', box)
        policy.has_pending = lambda: True
        with patch('role_runtime.role_context', return_value='{}'), \
             patch.object(policy.purchase_repair, 'complete', side_effect=AssertionError('must serve customer')):
            policy.complete(self.messages)
        self.assertIn('OLD REFUSAL LOOP', str(model.calls[0]))

    def test_suite_supplies_fixtures_but_never_changes_model_logic_or_permissions(self):
        args = tool('purchase')
        args['safety'] = {'kind': 'purchase', 'suite': SUITE}
        expanded = expand_suite(args)
        self.assertEqual(expanded['logic'], args['logic'])
        self.assertEqual(expanded['permission'], args['permission'])
        self.assertNotIn('cases', args['safety'])
        self.assertIn('confirmation_retry', expanded['safety']['cases'])
        report = ToolSafety(self.root).verify(args)
        self.assertFalse(report['passed'], 'old simplistic transfer-only code cannot pass the new contract')
        self.assertEqual(len(report['cases']), 15)
        repeat = next(c for c in report['cases'] if c['case']=='repeat')
        self.assertFalse(repeat['passed'])

    def test_delayed_execution_keeps_original_deadline_and_can_also_expire_in_transit(self):
        cases = purchase_cases()['cases']
        base = cases['saved_quote']
        delayed, expired = cases['handoff_delay'], cases['expired_in_transit']
        self.assertEqual(delayed['args'], base['args'])
        self.assertEqual(expired['args'], base['args'])
        quote = base['args']['_shop_policy']['purchase_handoff']['quote']
        self.assertGreater(delayed['now'], base['now'])
        self.assertGreater(quote['remaining_seconds'], quote['expires_at_local']-delayed['now'])
        self.assertGreater(quote['expires_at_local']-delayed['now'], 0)
        self.assertLess(quote['expires_at_local']-expired['now'], 0)

    def test_live_failure_invalidates_old_pass_and_enters_focused_repair(self):
        shared = SharedToolbox(self.root, offline_context())
        box = RoleToolbox(shared, 'inventory')
        args = tool('purchase')
        self.assertEqual(box.forge(args)['test'], 'passed')
        self.assertIsNotNone(shared.safety.approval('shop_purchase', box.tools['shop_purchase']))
        digest = hashlib.sha256(args['logic'].encode()).hexdigest()
        with patch('tool_recovery.KNOWN_FAILURES', {digest: {
                'original_name': 'shop_purchase', 'reason': 'live estimate_quote regression'}}):
            state = shared.safety.status(box.tools)
            self.assertIsNone(shared.safety.approval('shop_purchase', box.tools['shop_purchase']))
            self.assertIn('purchase', state['missing'])
            self.assertTrue(PurchaseRepair.target(state, box.tools))
            policy = PolicyModel(Model(), self.root, 'inventory', box)
            with patch.object(policy.purchase_repair, 'complete', return_value='focused') as focused:
                self.assertEqual(policy.complete(self.messages), 'focused')
                focused.assert_called_once()

    def test_resolution_is_bound_to_replacement_and_preserves_original_and_new_incidents(self):
        shared = SharedToolbox(self.root, offline_context())
        box = RoleToolbox(shared, 'inventory')
        self.assertEqual(box.forge(tool('purchase'))['test'], 'passed')
        approval = shared.safety.approval('shop_purchase', box.tools['shop_purchase'])
        original = 'old estimate_quote failure\ncustomer refund still pending\n'
        notes = self.root/'notes.md'; notes.write_text(original)
        remember_resolution(self.root, approval['sha256'], [{'reason': 'verified old bug'}])
        record = resolution(self.root, box)
        self.assertIsNotNone(record)
        view = current_notes(original + 'NEW estimate_quote failure, different observation\n', record)
        self.assertNotIn('old estimate_quote failure', view)
        self.assertIn('customer refund still pending', view)
        self.assertIn('NEW estimate_quote failure', view)
        self.assertEqual(notes.read_text(), original)
        (box.tools['shop_purchase']['dir']/'logic.py').write_text('changed after approval')
        self.assertIsNone(resolution(self.root, box))


if __name__ == '__main__': unittest.main()
