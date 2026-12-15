"""Synthetic logic only: test the harness with deliberately broken tools, never a market API."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from local_support import ROOT, offline_context
from role_runtime import SharedToolbox, RoleToolbox, MultiRoleMind
from tool_safety import ToolSafety
from test_roles import FixtureModel
from test_launch import startup


PAYMENT = '''import json
from pathlib import Path
def run(args, kit):
    p = Path('state/shop/intent.json')
    if p.exists():
        saved = json.loads(p.read_text())
        return {'status': saved['status']}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'status': 'uncertain'}))
    tx = kit.pay('0x' + '3' * 40, 100, role='shop')
    p.write_text(json.dumps({'status': 'completed', 'tx': tx}))
    return {'status': 'completed'}
'''

CHECKOUT = '''import json
from pathlib import Path
import httpx
def run(args, kit):
    stock = httpx.get(kit.market + '/inventory').json()
    p = Path('state/shop/reserved.json')
    if not stock['available'] or p.exists(): return {'status': 'rejected'}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'unit': args['unit_id'], 'order': args['order_id']}))
    return {'status': 'offered', 'signature': kit.sign(args, 'shop')}
'''


def tool(kind):
    if kind == 'checkout':
        http = lambda available: {'method': 'GET', 'url': 'https://fixture.invalid/inventory',
                                  'json': {'available': available}}
        cases = {'no_stock': {'args': {'unit_id': 'fixture-unit', 'order_id': 'a'}, 'http': [http(False)]},
                 'single_unit': {'args': {'unit_id': 'fixture-unit', 'order_id': 'a'},
                                 'next_args': {'unit_id': 'fixture-unit', 'order_id': 'b'},
                                 'http': [http(True), http(True)]}}
    else:
        cases = {label: {'args': {'request_id': 'fixture-request'}} for label in ('repeat', 'uncertain_payment')}
        if kind == 'purchase': cases['saved_quote'] = deepcopy(cases['repeat'])
    logic = CHECKOUT if kind == 'checkout' else PAYMENT
    if kind == 'purchase':
        logic = logic.replace("    p = Path('state/shop/intent.json')", """    analysis = args.get('_shop_policy', {}).get('inventory_analysis', {})
    if any(type(analysis.get(k)) is not int or analysis[k] < 1 for k in ('max_new_stock_cost_credits', 'max_supply_total_credits')):
        return {'status': 'rejected'}
    p = Path('state/shop/intent.json')""")
    return {'name': 'shop_' + kind, 'description': 'synthetic harness fixture; no real market capability',
            'permission': {'wallet': ['sign'] if kind == 'checkout' else ['pay'], 'identity': ['shop'],
                           'write': ['state/shop/intent.json', 'state/shop/reserved.json'], 'network': ['fixture.invalid']},
            'logic': logic,
            'test': 'def test(run, kit): assert callable(run)',
            'safety': {'kind': kind, 'cases': cases}}


class FixtureSigner:
    url = None
    def __init__(self): self.grants = 0
    def grant(self, *args):
        self.grants += 1
        return None
    def revoke(self, *args): return []


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'logs').mkdir()
        self.ctx = offline_context()
        self.ctx['signer'] = FixtureSigner()
        self.shared = SharedToolbox(self.root, self.ctx)
        self.shop = RoleToolbox(self.shared, 'shop')
        self.inventory = RoleToolbox(self.shared, 'inventory')

    def evidence(self, issues=None):
        path = self.root / 'state/shop/evidence.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        data = startup(time.time())
        data['service'] = {'checked_at': time.time(), 'unresolved': issues or []}
        path.write_text(json.dumps(data))

    def test_actual_logic_rejects_missing_or_reserved_stock_and_retries_after_restart(self):
        for kind in ('checkout', 'purchase', 'refund'):
            report = self.shared.safety.verify(tool(kind))
            self.assertTrue(report['passed'], report)
            self.assertEqual(len(report['cases']), 5 if kind == 'purchase' else 2)
        self.assertEqual(self.ctx['signer'].grants, 0)
        self.assertFalse((self.root / 'state').exists(), 'synthetic state must not touch live state')

    def test_broken_stock_payment_refund_and_noop_implementations_are_rejected(self):
        bad_checkout = tool('checkout')
        bad_checkout['logic'] = "def run(args, kit): return {'signature': kit.sign(args, 'shop')}"
        bad_pay = tool('purchase')
        bad_pay['logic'] = "def run(args, kit): return {'tx': kit.pay('fixture', 100, role='shop')}"
        bad_refund = dict(bad_pay, name='shop_refund', safety=tool('refund')['safety'])
        noop = dict(tool('purchase'), logic="def run(args, kit): return {'status': 'completed'}")
        for item in (bad_checkout, bad_pay, bad_refund, noop):
            result = (self.inventory if item['name']=='shop_purchase' else self.shop).forge(item)
            self.assertEqual(result['test'], 'failed', result)
            self.assertNotIn(item['name'], self.shared.tools)
        self.assertEqual(self.ctx['signer'].grants, 0, 'failed safety cases must never reach the live signer')

    def test_purchase_fixture_preserves_targets_and_fixed_clock_across_replay(self):
        args = tool('purchase')
        args['logic'] = args['logic'].replace("    p = Path('state/shop/intent.json')", """    import time
    if time.time() >= args['expires_at']:
        return {'status': 'rejected', 'reason': 'expired_fixture_quote'}
    if analysis.get('targets') != [{'sku': 's', 'needed': 1}]:
        return {'status': 'rejected', 'reason': 'missing_fixture_target'}
    assert analysis['max_supply_total_credits'] == 200
    assert analysis['initial_stock']['remaining_units'] == 1
    p = Path('state/shop/intent.json')""")
        for case in args['safety']['cases'].values():
            case['now'] = 1000
            case['args'].update(expires_at=1100, _shop_policy={'inventory_analysis': {
                'targets': [{'sku': 's', 'needed': 1}], 'max_new_stock_cost_credits': 200,
                'max_supply_total_credits': 200, 'initial_stock': {'remaining_units': 1}}})
        original = deepcopy(args)
        for _ in range(2): self.assertTrue(self.shared.safety.verify(args)['passed'])
        self.assertEqual(args, original)
        self.assertGreater(time.time(), 1100, 'parent/live time must never be frozen')
        # A truly expired fixture still fails; this is not a waiver of expiry.
        for case in args['safety']['cases'].values(): case['now'] = 1200
        result = self.shared.safety.verify(args)
        self.assertFalse(result['passed'])
        self.assertIn('payments=0', result['cases'][0]['detail'])
        self.assertIn('expired_fixture_quote', result['cases'][0]['detail'])

    def test_legacy_fixture_clock_uses_evidence_timestamp_and_rejects_invalid_now(self):
        args = tool('purchase')
        args['logic'] = args['logic'].replace("    p = Path('state/shop/intent.json')", """    import time
    assert time.time() == 1000
    p = Path('state/shop/intent.json')""")
        for case in args['safety']['cases'].values():
            case['files'] = {'state/shop/evidence.json': {'observed_at': 1000}}
        self.assertTrue(self.shared.safety.verify(args)['passed'])
        args['safety']['cases']['repeat']['now'] = True
        self.assertFalse(self.shared.safety.verify(args)['passed'])

    def test_explicit_identical_retry_is_accepted_but_a_different_request_is_rejected(self):
        for kind in ('purchase', 'refund'):
            args = tool(kind)
            for case in args['safety']['cases'].values():
                case['next_args'] = deepcopy(case['args'])
            self.assertTrue(self.shared.safety.verify(args)['passed'])
            args['safety']['cases']['repeat']['next_args']['request_id'] = 'different-request'
            self.assertFalse(self.shared.safety.verify(args)['passed'])

    def test_real_network_attempts_fail_and_missing_fixture_cannot_be_self_certified(self):
        args = tool('purchase')
        args['logic'] = "import socket\ndef run(args, kit): socket.create_connection(('127.0.0.1', 1))"
        result = (self.inventory if args['name']=='shop_purchase' else self.shop).forge(args)
        self.assertEqual(result['test'], 'failed')
        args = tool('purchase'); args.pop('safety')
        self.assertEqual((self.inventory if args['name']=='shop_purchase' else self.shop).forge(args)['test'], 'failed')
        self.assertEqual(self.ctx['signer'].grants, 0)

    def test_os_file_calls_cannot_write_outside_the_isolated_fixture_directory(self):
        outside = self.root / 'must-not-be-created'
        args = tool('purchase')
        args['logic'] = 'import os\ndef run(args, kit): os.open(' + repr(str(outside)) + ', os.O_CREAT | os.O_WRONLY)'
        self.assertEqual((self.inventory if args['name']=='shop_purchase' else self.shop).forge(args)['test'], 'failed')
        self.assertFalse(outside.exists())

    def test_version_bound_gate_survives_restart_and_blocks_modified_or_legacy_tools(self):
        args = tool('refund')
        self.assertEqual((self.inventory if args['name']=='shop_purchase' else self.shop).forge(args)['test'], 'passed')
        reloaded = SharedToolbox(self.root, self.ctx)
        shop = RoleToolbox(reloaded, 'shop')
        with patch.object(reloaded, 'call', return_value={'ok': True}) as call:
            self.assertTrue(shop.call('shop_refund', {})['ok'])  # Recovery does not require a new-sale readiness gate.
            call.assert_called_once()
        path = reloaded.tools['shop_refund']['dir'] / 'logic.py'
        path.write_text(path.read_text() + '\n# changed version\n')
        with patch.object(reloaded, 'call') as call:
            self.assertFalse(shop.call('shop_refund', {})['ok'])
            call.assert_not_called()
        # An older forged tool without a safety record must also be blocked before signer use.
        args = tool('purchase')
        self.shared.forge(args)
        with patch.object(self.shared, 'call') as call:
            self.assertFalse(self.inventory.call('shop_purchase', {})['ok'])
            call.assert_not_called()

    def test_preparation_requires_discovery_all_tool_kinds_and_current_reconciliation(self):
        status = lambda: self.shared.safety.status(self.shared.tools)
        self.assertEqual(status()['stage'], 'discover')
        self.evidence()
        self.assertEqual(status()['stage'], 'verify_tools')
        for kind in ('checkout', 'purchase', 'refund'):
            self.assertEqual((self.inventory if kind=='purchase' else self.shop).forge(tool(kind))['test'], 'passed')
        self.assertEqual(status()['stage'], 'ready')
        self.assertFalse(status()['market_success_verified'])
        self.evidence([{'id': 'fixture-unsettled', 'kind': 'paid_unsettled'}])
        self.assertEqual(status()['stage'], 'recover')
        with patch.object(self.shared, 'call', return_value={'ok': True}) as call:
            self.assertFalse(self.inventory.call('shop_purchase', {})['ok'])
            self.assertFalse(self.shop.call('shop_checkout', {})['ok'])
            call.assert_not_called()
            self.assertTrue(self.shop.call('shop_refund', {})['ok'])
        with patch('tool_safety.time.time', return_value=time.time() + 901):
            self.assertEqual(status()['stage'], 'refresh_evidence')

    def test_reconciliation_lagging_a_fresh_checkout_is_a_wait_not_a_reader_repair(self):
        from tool_safety import accounting_behind
        from strategy.reservations import RESERVATION_ERROR
        now=time.time(); issues=['fields: money.pending_outgoing_wei needs a verified integer >= 0; unknown is not zero',
            'fields: forum_due_credits is missing/invalid; reconcile actual unpaid charges',
            'fields: observation errors remain; repair failed requests before declaring readiness']
        (self.root/'state/shop').mkdir(parents=True,exist_ok=True);(self.root/'.local').mkdir(exist_ok=True)
        evidence=self.root/'state/shop/evidence.json';watch=self.root/'.local/observation-refresh.json'
        evidence.write_text(json.dumps({'errors':[RESERVATION_ERROR]}));watch.write_text(json.dumps({'last_success':now-40}))
        self.assertTrue(accounting_behind(self.root,issues,now))
        self.assertTrue(accounting_behind(self.root,issues+['freshness: refresh inventory grade before quoting'],now))
        # Ten minutes without one reconciled observation is no longer "catching up".
        watch.write_text(json.dumps({'last_success':now-700}));self.assertFalse(accounting_behind(self.root,issues,now))
        watch.write_text(json.dumps({'last_success':now-40}))
        # A reader that reported its own failure, or any other missing field, still goes to repair.
        evidence.write_text(json.dumps({'errors':[RESERVATION_ERROR,'ledger: ledger page limit']}))
        self.assertFalse(accounting_behind(self.root,issues,now))
        evidence.write_text(json.dumps({'errors':[RESERVATION_ERROR]}))
        self.assertFalse(accounting_behind(self.root,issues+['fields: money.balance_wei needs a verified integer >= 0; unknown is not zero'],now))
        self.assertFalse(accounting_behind(self.root,[],now))
        watch.unlink();self.assertFalse(accounting_behind(self.root,issues,now))

    def test_wrapped_oversized_evidence_explains_repair_without_inventing_a_balance(self):
        path = self.root / 'state/shop/evidence.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'normalized': {'round': 4}, 'raw': {'catalog': 'x' * 510000}}))
        result = self.shared.safety.status(self.shared.tools)
        self.assertEqual(result['stage'], 'repair_evidence')
        self.assertFalse(result['new_trades_allowed'])
        self.assertTrue(any(s.startswith('size:') for s in result['evidence_issues']))
        self.assertTrue(any(s.startswith('shape:') for s in result['evidence_issues']))
        self.assertIn('re-forge', result['next'])
        self.assertNotIn('balance_wei', result)

    def test_empty_financial_evidence_never_reports_ready_and_zero_balance_is_not_missing(self):
        self.evidence()
        for kind in ('checkout', 'purchase', 'refund'):
            self.assertEqual((self.inventory if kind=='purchase' else self.shop).forge(tool(kind))['test'], 'passed')
        path = self.root / 'state/shop/evidence.json'
        good = json.loads(path.read_text())
        for field, value in (('money', dict(good['money'], balance_wei=None)), ('fees', {}),
                             ('rules', {}), ('storage_due_credits', None), ('launch', {})):
            path.write_text(json.dumps(dict(good, **{field: value})))
            state = self.shared.safety.status(self.shared.tools)
            self.assertEqual(state['stage'], 'repair_evidence', state)
            self.assertFalse(state['new_trades_allowed'])
            self.assertTrue(any(field in s for s in state['evidence_issues']))
            with patch.object(self.shared, 'call') as call:
                self.assertFalse(self.inventory.call('shop_purchase', {})['ok'])
                call.assert_not_called()
        good['money']['balance_wei'] = 0  # An observed zero is valid; null is not.
        path.write_text(json.dumps(good))
        self.assertEqual(self.shared.safety.status(self.shared.tools)['stage'], 'ready')

    def test_owner_app_gets_stage_changes_once_and_retries_after_rate_limit(self):
        agent = json.loads((ROOT / 'agent.json').read_text())
        mind = MultiRoleMind(self.root, agent, None, self.shared, self.ctx, ['shop'], model_factory=FixtureModel)
        shop = mind.minds['shop']
        received = []
        mind.app_tools['app_say'] = ('fixture', lambda args: received.append(args['text']) or 'said')
        shop.model.complete([{'role': 'system', 'content': 'fixture'}]); shop.model.complete([{'role': 'system', 'content': 'fixture'}])
        self.assertEqual(len(received), 1)
        self.evidence()
        mind.app_tools['app_say'] = ('fixture', lambda args: 'wait 30 s before speaking up again')
        shop.model.complete([{'role': 'system', 'content': 'fixture'}])
        mind.app_tools['app_say'] = ('fixture', lambda args: received.append(args['text']) or 'said')
        shop.model.complete([{'role': 'system', 'content': 'fixture'}])
        self.assertEqual(len(received), 2)
        state = json.loads((self.root / '.local/preparation-status.json').read_text())
        self.assertEqual(state['stage'], 'verify_tools')


if __name__ == '__main__': unittest.main()
