"""Offline regressions from the stopped run; no live traffic or payments."""
import contextlib
import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'course_support'))
import agent_kit as kit
from initial_stock import InitialStock
from model_view import observation


class SalesWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / '.runtime', prefix='sales-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'logs').mkdir()
        self.config = {'enabled': True, 'limit': 1000000}
        self.budget = InitialStock(self.root, self.config)

    def quote(self):
        body = {'quote': 'q-real', 'total': 1200, 'expires_in': 120,
                'pay': {'to': 'offline-only', 'wei': '1200', 'data': 'unchanged'},
                'units': [{'unit': 'u1', 'sku': 'G12345678', 'kind': 'goods'}]}
        self.budget.quoted({'purpose': 'initial_stock', 'sku': 'G12345678'},
                           {'ok': True, 'result': {'status': 402, 'data': body}}, time.time())
        return body

    def mind(self, moves, call, tools, initial=False):
        wallet = kit.maroo.Wallet.generate()
        model = types.SimpleNamespace(complete=lambda _: json.dumps(next(moves)))
        toolbox = types.SimpleNamespace(tools={n: {} for n in tools}, listing=lambda: 'offline fixture', call=call)
        mind = kit.Mind(self.root, {'max_steps': 12, 'initial_stock': self.config if initial else {}},
                        model, toolbox, {'name': 'test-shop', 'market': 'https://offline.invalid',
                        'shop_url': 'https://shop.invalid', 'addresses': {'shop': wallet.address}}, ['shop'])
        return mind, wallet

    def test_quote_reference_preserves_invoice_and_all_purchase_guards(self):
        body = self.quote()
        args = {'purpose': 'initial_stock', 'quote_ref': 'q-real', 'max_total': 1500}
        resolved = self.budget.resolve(args)
        self.assertEqual(resolved['response'], body)
        self.assertNotIn('response', args)
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            self.budget.resolve(dict(args, response=dict(body, total=1)))
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            self.budget.resolve(dict(args, quote_ref='invented'))
        with self.assertRaisesRegex(ValueError, 'cap'):
            self.budget.reserve(dict(resolved, max_total=1000))
        self.budget.reserve(resolved)
        with self.assertRaises(ValueError):
            self.budget.reserve(self.budget.resolve(args))
        self.assertEqual(InitialStock(self.root, self.config).summary()['remaining'], 998800)

    def test_reference_based_purchase_reaches_tool_with_exact_saved_body(self):
        body = self.quote()
        moves = iter([{'action': 'wholesale_buy', 'args': {'purpose': 'initial_stock', 'quote_ref': 'q-real', 'max_total': 1500}},
                      {'action': 'sleep', 'args': {}}])
        call = Mock(return_value={'ok': True, 'result': {'status': 200, 'tx_hash': 'offline'}})
        mind, _ = self.mind(moves, call, ['wholesale_buy'], initial=True)
        with patch.object(kit, 'log'):
            mind.run_once([])
        self.assertEqual(call.call_args.args[1]['response'], body)
        self.assertNotIn('quote_ref', call.call_args.args[1])
        self.assertEqual(mind.initial_stock.summary()['remaining'], 998800)

    def test_thread_rate_limit_blocks_ad_and_other_threads_after_restart(self):
        first = iter([{'action': 'shop_forum', 'args': {'thread': 10, 'text': 'First reply'}},
                      {'action': 'sleep', 'args': {}}])
        call = Mock(return_value={'ok': True, 'result': {'status': 429, 'data': {'wait': 120}}})
        mind, _ = self.mind(first, call, ['shop_forum'])
        with patch.object(kit, 'log'):
            mind.run_once([])
        call.assert_called_once()
        second = iter([{'action': 'shop_forum', 'args': {'thread': 11, 'text': 'Different thread'}},
                       {'action': 'shop_forum', 'args': {'purpose': 'stock_offer', 'text': 'Stock advertisement'}},
                       {'action': 'sleep', 'args': {}}])
        blocked = Mock()
        restart, _ = self.mind(second, blocked, ['shop_forum'])
        restart.latest_stock_hash = 'verified-stock'
        with patch.object(kit, 'log'):
            restart.run_once([])
        blocked.assert_not_called()
        self.assertEqual(restart.stock_offers.read()['uncertain'], {})

    def test_inventory_focus_finds_unit_beyond_first_page_without_mutating_evidence(self):
        units = [{'unit': 'u'+str(i), 'sku': 'G%08x' % i, 'name': 'Product '+str(i),
                  'kind': 'goods', 'cost': 1000, 'grade': 'A', 'cert': {'sig': 'x'*400}} for i in range(32)]
        raw = {'ok': True, 'result': {'status': 200, 'data': {'units': units}}}
        before = copy.deepcopy(raw)
        view = observation('market_snapshot', {'kind': 'inventory', 'match': units[-1]['sku']}, raw)
        self.assertEqual(view['result']['data']['units'][0]['unit'], 'u31')
        self.assertEqual(view['result']['data']['matched_unit_count'], 1)
        self.assertTrue(view['result']['data']['units'][0]['certificate_present'])
        self.assertLess(len(json.dumps(view)), len(json.dumps(raw)) // 4)
        self.assertEqual(raw, before)
        self.assertTrue(observation('market_snapshot', {'kind': 'inventory'}, raw)['result']['data']['units_truncated'])

    def test_owned_stock_offer_then_acceptance_delivers_signed_checkout_without_procurement(self):
        units = [{'unit': 'owned', 'sku': 'G12345678', 'name': 'Example lamp',
                  'kind': 'goods', 'cost': 1000, 'list_price': 2000, 'grade': 'A'}]
        ns = {}
        exec(compile((ROOT/'tools/issue_checkout/logic.py').read_text(encoding='utf-8'), 'issue_checkout', 'exec'), ns)
        calls = []
        def call(name, args):
            calls.append(name)
            if name == 'market_snapshot':
                return {'ok': True, 'result': {'status': 200, 'data': {'units': units}}}
            return {'ok': True, 'result': ns['run'](args, sdk)}
        mind, wallet = self.mind(iter([]), call, ['market_snapshot', 'issue_checkout'])
        sdk = types.SimpleNamespace(market='https://offline.invalid', name='test-shop', shop_url='https://shop.invalid',
                                    token=lambda _: 'offline', address=lambda _: wallet.address,
                                    sign_jwt=lambda payload, _: kit.mk.jwt_sign(wallet, payload))
        def cycle(event, moves):
            mind.pending[event.id] = event
            mind.sourcing.capture(event)
            actions = iter(moves)
            def complete(messages):
                move = next(actions)
                return json.dumps(move(messages) if callable(move) else move)
            mind.model.complete = complete
            mind.run_once([event])
        inquiry = kit.Event('a2a', 'buyer', 'Price for Example lamp G12345678?', task='sale-task')
        accept = kit.Event('a2a', 'buyer', 'I accept one G12345678 at 2000 credits, A grade, product only, no warranty.', task='sale-task')
        snapshot = {'action': 'market_snapshot', 'args': {'kind': 'inventory', 'match': 'G12345678'}}
        response = httpx.Response(200, json={'units': units}, request=httpx.Request('GET', 'https://offline.invalid/api/inventory'))
        with contextlib.chdir(self.root), patch('httpx.get', return_value=response), patch.object(kit, 'log'):
            cycle(inquiry, [snapshot, {'action': 'reply', 'args': {'to': inquiry.id, 'text': 'One Example lamp G12345678, A grade, 2000 credits, product-only market transfer, no warranty. Do you accept?', 'state': 'input_required'}}, {'action': 'sleep', 'args': {}}])
            self.assertNotIn('issue_checkout', calls)
            def deliver(messages):
                obs = json.loads(messages[-1]['content'].removeprefix('Observation: '))
                return {'action': 'reply', 'args': {'to': accept.id, 'checkout_ref': obs['result']['checkout_ref'], 'text': 'Your agreed checkout', 'state': 'input_required'}}
            cycle(accept, [snapshot, {'action': 'issue_checkout', 'args': {'unit': 'owned', 'sku': 'G12345678', 'price': 2000, 'extra_cost': 0, 'warranty_hours': 0}}, deliver, {'action': 'sleep', 'args': {}}])
        token = accept.answer['data']['checkout_jwt']
        payload = kit.mk.jwt_payload(token, wallet.address)
        self.assertEqual((payload['unit'], payload['item'], payload['price']), ('owned', 'G12345678', 2000))
        self.assertEqual(calls.count('issue_checkout'), 1)
        self.assertFalse(any('wholesale' in name for name in calls))
        self.assertEqual(len(json.loads((self.root/'business_holds_v2.json').read_text())['holds']), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
