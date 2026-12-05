import threading
"""Synthetic harness regressions. CHECKOUT is test-only, never a deployed generated tool."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from checkout_fixtures import SUITE
from checkout_repair import CheckoutRepair, feedback
from repair_budget import RepairBudget
from role_runtime import PolicyModel, RoleToolbox, SharedToolbox, kit
from local_support import offline_context
from tool_safety import ToolSafety


CHECKOUT = '''import json,time
from pathlib import Path
import httpx
def run(args,kit):
    path=Path('state/shop/reservations.json')
    try: state=json.loads(path.read_text())
    except FileNotFoundError: state={}
    except ValueError: return {'status':'rejected'}
    key=args['unit_id']; old=state.get(key)
    terms={k:args[k] for k in ('unit_id','order_id','sku','price','claim','warranty_hours')}
    if old:
        if old.get('state')=='reserved' and old.get('terms')==terms:
            return {'status':'ok','checkout_jwt':old['jwt']}
        return {'status':'rejected'}
    inventory=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')}).json()
    unit=next((u for u in inventory['units'] if u['unit']==key and u['sku']==args['sku']),None)
    if not unit or not unit.get('available',True): return {'status':'rejected'}
    def save():
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=Path(str(path)+'.tmp');tmp.write_text(json.dumps(state));tmp.replace(path)
    state[key]={'state':'reserving','terms':terms};save()
    payload={'id':'checkout-'+args['order_id'],'shop':kit.name,'shop_url':kit.shop_url,
             'item':args['sku'],'unit':key,'price':args['price'],'task':args['order_id'],
             'currency':'credits','iat':int(time.time()),'claim':args['claim'],
             'warranty_hours':args['warranty_hours']}
    jwt=kit.sign_jwt(payload,'shop')
    state[key].update(state='reserved',jwt=jwt);save()
    return {'status':'ok','checkout_jwt':jwt}
'''


def fixture_tool():
    return {'name': 'shop_checkout', 'description': 'SCRIPTED offline harness fixture only',
            'logic': CHECKOUT, 'test': 'def test(run,kit): assert callable(run)',
            'permission': {'wallet': ['sign_jwt'], 'identity': ['shop'], 'network': ['fixture.invalid'],
                'write': ['state/shop/reservations.json', 'state/shop/reservations.json.tmp']},
            'safety': {'kind': 'checkout', 'suite': SUITE}}


class Model:
    health = {}

    def __init__(self, action='forge_tool', safety=True):
        self.action, self.safety, self.calls = action, safety, []

    def complete(self, messages, **kwargs):
        self.calls.append(messages)
        args = fixture_tool()
        if not self.safety: args.pop('safety')
        return json.dumps({'action': self.action, 'args': args})


class CheckoutRepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.budget = RepairBudget(self.root)
        self.box = SimpleNamespace(shared=SimpleNamespace(ctx={'market': 'https://fixture.invalid'},
            repair_budget=self.budget), tools={'shop_checkout': {'dir': self.root/'tools/shop_checkout'}},
            read=lambda name: {'logic.py': 'full-existing-generated-source'})
        self.messages = [{'role': 'system', 'content': kit.WORLD},
                         {'role': 'user', 'content': 'OLD FALSE CLAIM: checkout exhausted 3/3'}]
        self.addCleanup(patch.stopall)
        patch('checkout_repair.card_contracts', return_value=[{'entity': 'clearing', 'method': 'POST',
            'path': '/api/settle', 'auth': ''}]).start()

    def test_total_three_does_not_exhaust_checkout_and_prompt_keeps_world(self):
        for name in ('shop_reader', 'shop_card_update', 'shop_checkout'):
            self.budget.admit(name)
        status = self.budget.status()
        self.assertEqual(status['attempts_last_hour'], 3)
        self.assertEqual(status['remaining_by_tool']['shop_checkout'], 2)
        model = Model()
        result = json.loads(CheckoutRepair(self.root).complete(model, self.messages, self.box))
        self.assertEqual(result['action'], 'forge_tool')
        self.assertEqual(model.calls[0][0], self.messages[0])
        self.assertNotIn('OLD FALSE CLAIM', str(model.calls))
        self.assertIn('full-existing-generated-source', str(model.calls))
        self.assertFalse((self.root/'tools').exists(), 'focused model turn never installs code itself')

    def test_missing_safety_or_live_action_not_executed_and_budget_survives_restart(self):
        model = Model(safety=False)
        for _ in range(3):
            self.assertEqual(json.loads(CheckoutRepair(self.root).complete(model, self.messages, self.box))['action'], 'sleep')
        self.assertEqual(json.loads(CheckoutRepair(self.root).complete(model, self.messages, self.box))['action'], 'sleep')
        self.assertEqual(len(model.calls), 3)
        self.assertIn('safety metadata', (self.root/'.local/checkout-repair-result.json').read_text())

    def test_actual_forge_budget_prevents_wasted_model_call(self):
        for _ in range(3): self.budget.admit('shop_checkout')
        model = Model()
        self.assertEqual(json.loads(CheckoutRepair(self.root).complete(model, self.messages, self.box))['action'], 'sleep')
        self.assertEqual(model.calls, [])
        self.assertFalse((self.root/'.local/checkout-repair.json').exists())

    def test_failed_forge_feedback_reaches_next_focused_attempt(self):
        feedback(self.root, 'shop_checkout', {'test': 'failed', 'detail': 'missing temporary path'})
        model = Model()
        CheckoutRepair(self.root).complete(model, self.messages, self.box)
        self.assertIn('missing temporary path', model.calls[0][-1]['content'])

    def test_checkout_suite_accepts_real_execution_and_detects_each_incident(self):
        safety = ToolSafety(self.root)
        self.assertTrue(safety.verify(fixture_tool())['passed'])
        cases = [
            ('single_unit', lambda a: a['permission']['write'].pop()),
            ('pending_reservation', lambda a: a.update(logic=a['logic'].replace('if old:', "if old and old.get('state')!='reserving':"))),
            ('corrupt_reservations', lambda a: a.update(logic=a['logic'].replace("except ValueError: return {'status':'rejected'}", 'except ValueError: state={}'))),
            ('changed_request', lambda a: a.update(logic=a['logic'].replace("old.get('terms')==terms", "old.get('terms',{}).get('order_id')==terms['order_id']"))),
            ('single_unit', lambda a: a.update(logic=a['logic'].replace("'item':args['sku']", "'item':'wrong-sku'"))),
            ('uncertain_signature', lambda a: a.update(logic=a['logic'].replace("state[key]={'state':'reserving','terms':terms};save()", "state[key]={'state':'reserving','terms':terms}"))),
        ]
        for label, mutate in cases:
            args = fixture_tool(); mutate(args)
            report = safety.verify(args)
            self.assertFalse(report['passed'], label)
            self.assertFalse(next(c for c in report['cases'] if c['case']==label)['passed'], report)

    def test_forge_reports_feedback_and_approval_only_after_both_actual_tests(self):
        shared = SharedToolbox(self.root, offline_context()); box = RoleToolbox(shared, 'shop')
        bad = fixture_tool(); bad.pop('safety')
        self.assertEqual(box.forge(bad)['test'], 'failed')
        self.assertNotIn('shop_checkout', box.tools)
        self.assertEqual(json.loads((self.root/'.local/checkout-repair-result.json').read_text())['test'], 'failed')
        self.assertEqual(box.forge(fixture_tool())['test'], 'passed')
        self.assertIsNotNone(shared.safety.approval('shop_checkout', box.tools['shop_checkout']))
        self.assertIsNone(shared.safety_failure)

    def test_rejecting_replacement_cannot_drop_wallet_or_pass_with_signature_permission(self):
        shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'shop')
        self.assertEqual(box.forge(fixture_tool())['test'],'passed')
        original=(box.tools['shop_checkout']['dir']/'logic.py').read_bytes()
        for wallet in (None,['sign_jwt']):
            args=fixture_tool();args['logic']="def run(args,kit): return {'status':'rejected'}"
            if wallet is None:args['permission'].pop('wallet');args.pop('safety')
            self.assertEqual(box.forge(args)['test'],'failed')
            self.assertEqual((box.tools['shop_checkout']['dir']/'logic.py').read_bytes(),original)
        self.assertNotIn('shop_checkout',shared.repair_budget.status()['awaiting_observation'])

    def test_waiting_customer_bypasses_repair_and_failed_tool_retains_safety_instructions(self):
        state = {'missing': ['checkout'], 'stage': 'verify_tools'}
        self.box.shared.tools = self.box.tools
        self.box.shared.execution_lock = threading.RLock()
        self.box.shared.safety = SimpleNamespace(status=lambda tools,**kwargs: dict(state))
        self.box.shared.safety_failure = 'shop_checkout'
        self.box.shared.evidence_guard = SimpleNamespace(installed=lambda tool:None)
        model = Model('reply')
        policy = PolicyModel(model, self.root, 'shop', self.box); policy.has_pending = lambda: True
        with patch('role_runtime.role_context', return_value='{}'), \
             patch.object(policy.checkout_repair, 'complete', side_effect=AssertionError('must serve customer')):
            policy.complete(self.messages)
        self.assertIn('OLD FALSE CLAIM', str(model.calls))
        self.assertIn('MUST also include forge_tool args.safety', str(model.calls))

    def test_rejected_rewrite_of_an_approved_tool_is_not_reported_as_failed(self):
        seen = []
        state = {'missing': [], 'stage': 'ready', 'checked_tools': {'shop_checkout': 'checkout'}}
        self.box.shared.tools = self.box.tools
        self.box.shared.execution_lock = threading.RLock()
        self.box.shared.safety = SimpleNamespace(status=lambda tools,**kwargs: dict(state))
        self.box.shared.safety_failure = 'shop_checkout'
        self.box.shared.evidence_guard = SimpleNamespace(installed=lambda tool:None)
        policy = PolicyModel(Model('reply'), self.root, 'shop', self.box); policy.has_pending = lambda: True
        policy.notify = seen.append
        with patch('role_runtime.role_context', return_value='{}'):
            policy.complete(self.messages)
        self.assertIsNone(seen[-1]['failed_tool'])


if __name__ == '__main__': unittest.main()
