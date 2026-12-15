"""The strategist's ReAct loop: read-only look-ups over a snapshot, then a plan through the usual gates."""
import json
import unittest
from unittest.mock import patch

from analyst_loop import Desk, run, with_found, TOOLS, FINAL
from test_analyst import AnalystTests
from test_launch import startup

SHOP = 'https://shop.fixture.invalid'
CATALOG = {'rice': {'name': '쌀 5kg', 'kind': 'food', 'category': '식품>쌀', 'list_price': 22000},
           'salmon': {'name': '순살 연어 구이 240g', 'kind': 'food', 'category': '식품>해산물>가공/조리 생선', 'list_price': 20900},
           'pan': {'name': '프라이팬 28cm', 'kind': 'goods', 'category': '주방>조리도구', 'list_price': 19500}}
INPUTS = [{'id': 'q3', 'conversation': 'c3', 'origin': 'received_a2a', 'at': 19960, 'text': '조리된 생선 반찬 있나요', 'candidates': []},
          {'id': 'q4', 'conversation': 'c4', 'origin': 'received_a2a', 'at': 19965, 'text': '아이 먹일 생선 반찬 찾아요', 'candidates': []},
          {'id': 'town:kim', 'conversation': 'town:kim', 'origin': 'town', 'at': 19990, 'text': '쌀이 떨어졌네', 'candidates': []}]
LEDGER = [{'kind': 'settle', 'ts': 9000, 'data': {'sku': 'salmon', 'grade': 'B', 'amount': 13003, 'shop': 'https://other.invalid', 'unit': 'x1'}},
          {'kind': 'settle', 'ts': 9500, 'data': {'sku': 'salmon', 'grade': 'B', 'amount': 11444, 'shop': 'https://other.invalid', 'unit': 'x2'}},
          {'kind': 'settle', 'ts': 9800, 'data': {'sku': 'rice', 'grade': 'B', 'amount': 13000, 'shop': SHOP+'/', 'unit': 'u1'}},
          {'kind': 'supply', 'ts': 10000, 'data': {}}]
PURCHASES = {'a': {'status': 'confirmed', 'quote_response': {'total': 10000},
                   'result': {'units': [{'unit': 'u1', 'sku': 'rice', 'grade': 'A', 'supplied_at': 2600}]}}}


def desk(**kw):
    return Desk(INPUTS, CATALOG, {'supply': {'rice': {'units': 182, 'shops': 30}},
                                  'feelings': [{'feeling': '또 확인이네', 'good': False}, {'feeling': '잘 샀네', 'good': True}, {'feeling': '또 확인이네', 'good': False}]},
                LEDGER, [SHOP], PURCHASES, [{'sku': 'rice'}], kw.get('brake', lambda sku: 'Stock brake: fixture' if sku == 'rice' else None), '살림채움')


class Scripted:
    def __init__(self, moves): self.moves, self.seen = list(moves), []

    def complete(self, messages, **kwargs):
        self.seen.append([dict(m) for m in messages])
        move = self.moves.pop(0)
        return move if isinstance(move, str) else json.dumps(move, ensure_ascii=False)


def move(action, **args): return {'thought': 'fixture', 'action': action, 'args': args}


class DeskTests(unittest.TestCase):
    def test_each_tool_answers_from_the_snapshot_only(self):
        d = desk()
        asked = d.analyst_requests('생선')
        self.assertEqual((asked['matches'], asked['people'], asked['by_origin']), (2, 2, {'received_a2a': 2}))
        self.assertEqual([r['id'] for r in asked['rows']], ['q3', 'q4'])
        found = d.analyst_search_catalog('생선 연어', kind='food', max_list_price=21000)
        self.assertEqual([p['sku'] for p in found['products']], ['salmon']); self.assertIn('salmon', d.found)
        self.assertEqual(d.analyst_search_catalog('프라이팬', kind='food')['matches'], 0)
        sales = d.analyst_market_sales('salmon')
        self.assertEqual((sales['sales'], sales['shops'], sales['by_grade']['B']['median']), (2, 1, 11444))
        ours = d.analyst_our_record('rice')
        self.assertEqual((ours['units_bought'], ours['units_sold'], ours['in_stock_now']), (1, 1, 1))
        self.assertEqual(ours['sales'][0]['hours_to_sell'], 2.0); self.assertEqual(ours['sales'][0]['sold_grade'], 'B')
        self.assertIn('Stock brake', ours['buying_refused_now_because'])
        self.assertIsNone(d.analyst_our_record('salmon')['buying_refused_now_because'])
        self.assertEqual(d.analyst_market_supply('rice')['other_shops'], 30)
        self.assertEqual(d.analyst_market_supply('salmon')['other_shops_units'], 0)
        feelings = d.analyst_customer_feelings()
        self.assertEqual((feelings['good'], feelings['bad'], feelings['what_they_said'][0]), (1, 2, ('또 확인이네', 2)))
        for name in TOOLS: self.assertTrue(callable(getattr(d, name)), name)
        self.assertEqual(d.analyst_market_sales('nope'), {'error': 'unknown sku'})


class LoopTests(unittest.TestCase):
    def test_thought_action_observation_until_the_plan(self):
        model = Scripted([move('analyst_requests', keyword='생선'), move('analyst_search_catalog', query='생선'),
                          move('not_a_tool'), move(FINAL, targets=[{'sku': 'salmon'}])])
        logged = []
        targets, steps = run(model, 'system', 'brief', desk(), log=logged.append)
        self.assertEqual(targets, [{'sku': 'salmon'}]); self.assertEqual([s['action'] for s in steps][:3], ['analyst_requests', 'analyst_search_catalog', 'not_a_tool'])
        self.assertIn('q3', model.seen[1][-1]['content']); self.assertTrue(model.seen[1][-1]['content'].startswith('Observation: '))
        self.assertIn('순살 연어', model.seen[2][-1]['content']); self.assertIn('unknown action', model.seen[3][-1]['content'])
        self.assertEqual([r['action'] for r in logged], ['analyst_requests', 'analyst_search_catalog', 'not_a_tool', 'analyst_plan'])
        self.assertEqual(logged[-1]['args'], {'targets': ['salmon']})
        for name in TOOLS: self.assertIn(name, model.seen[0][1]['content'])

    def test_last_turn_is_announced_and_a_run_without_a_plan_returns_none(self):
        model = Scripted([move('analyst_requests', keyword='쌀')]*3)
        targets, steps = run(model, 'system', 'brief', desk(), max_steps=3)
        self.assertIsNone(targets); self.assertEqual(len(steps), 3)
        self.assertIn('last turn', model.seen[2][-1]['content'])
        paused = Scripted([{'thought': '[harness] model failure cooldown; no model decision or market action', 'action': 'sleep', 'args': {}}])
        self.assertEqual(run(paused, 'system', 'brief', desk())[0], None); self.assertEqual(len(paused.seen), 1)

    def test_a_product_found_by_search_becomes_a_candidate_only_of_the_requests_cited_for_it(self):
        d = desk(); d.analyst_search_catalog('연어')
        target = {'sku': 'salmon', 'sources': [{'id': 'q3', 'excerpt': '생선 반찬'}]}
        rows = with_found(INPUTS, [target, {'sku': 'pan', 'sources': [{'id': 'q4', 'excerpt': '생선'}]}], d)
        self.assertEqual([c['sku'] for c in rows[0]['candidates']], ['salmon']); self.assertEqual(rows[0]['candidates'][0]['found_by'], 'strategist_search')
        self.assertEqual(rows[1]['candidates'], []); self.assertEqual(INPUTS[0]['candidates'], [])   # 'pan' was never looked up; inputs untouched


class AnalystLoopIntegration(AnalystTests):
    """The real analyst with the fixture shop: shadow mode records, live mode plans, both through the gates."""

    def setUp(self):
        super().setUp()
        from strategy.reactive import save, read
        self.catalog.append({'sku': 'salmon', 'name': '순살 연어 구이 240g', 'kind': 'food', 'category': '식품>해산물', 'list_price': 20900})
        save(self.root/'state/shop/evidence_raw.json', {'raw': {'catalog': self.catalog, 'ledger': []}})
        inbox = read(self.root/'.local/demand-inbox.json')
        inbox += [{'id': 'q3', 'conversation': 'c3', 'text': '조리된 생선 반찬 있나요', 'at': 19960, 'source': SHOP, 'origin': 'received_a2a', 'identity_verified': False},
                  {'id': 'q4', 'conversation': 'c4', 'text': '아이 먹일 생선 반찬 찾아요', 'at': 19965, 'source': SHOP, 'origin': 'received_a2a', 'identity_verified': False}]
        save(self.root/'.local/demand-inbox.json', inbox)
        self.salmon = {'sku': 'salmon', 'qty': 1, 'reason': '생선 반찬 문의가 두 번 있었습니다. 연어 구이를 한 개 들입니다.', 'min_grade': 'B',
                       'pricing': {'expected_sale_price': 12000, 'basis': 'fixture'},
                       'sources': [{'id': 'q3', 'excerpt': '생선 반찬'}, {'id': 'q4', 'excerpt': '생선 반찬'}]}

    def plan_with(self, mode, moves):
        from strategy.reactive import read
        self.owner.agent.setdefault('analyst', {})['loop'] = mode
        analyst = self.owner.minds['analyst']; model = Scripted(moves); analyst.model.complete = model.complete
        data = startup(20000); data['launch']['spent_credits'] = 8020
        with patch('analyst_agent.time.time', return_value=20000), patch('strategy.runtime.read_evidence', return_value=data), \
             patch('strategy.runtime.role_context', return_value='{}'):
            result = analyst.work()
        record = [json.loads(l) for l in (self.root/'logs/analyst-loop.jsonl').read_text().splitlines()][-1]
        return result, record, read(self.root/'.local/buy-plan.json'), model

    def test_shadow_mode_keeps_the_single_shot_plan_and_records_the_loop(self):
        classic = move('write_note', targets=[self.target])
        result, record, plan, model = self.plan_with('shadow', [classic, move('analyst_search_catalog', query='생선 연어'), move(FINAL, targets=[self.salmon])])
        self.assertEqual((result['status'], result['by'], result['skus']), ('planned', 'single_shot', ['rice']))
        self.assertEqual([t['sku'] for t in plan['targets']], ['rice'])
        self.assertEqual((record['mode'], record['outcome'], record['skus']), ('shadow', 'valid', ['salmon']))
        self.assertEqual((record['only_in_loop'], record['only_in_single_shot'], record['found_by_search']), (['salmon'], ['rice'], ['salmon']))
        self.assertEqual(record['tools_used'], ['analyst_search_catalog'])
        log = [json.loads(l) for l in (self.root/'logs/react.jsonl').read_text().splitlines()]
        self.assertEqual([r['action'] for r in log if r.get('role') == 'analyst'][-2:], ['analyst_search_catalog', 'analyst_plan'])

    def test_live_mode_uses_the_loop_plan_and_falls_back_when_it_is_not_valid(self):
        result, record, plan, model = self.plan_with('live', [move('analyst_requests', keyword='생선'), move('analyst_search_catalog', query='연어'), move(FINAL, targets=[self.salmon])])
        self.assertEqual((result['by'], result['skus']), ('loop', ['salmon']))
        target = plan['targets'][0]; self.assertGreater(target['max_total_credits'], 0)
        row = next(r for r in plan['inputs'] if r['id'] == 'q3'); self.assertEqual(row['candidates'][-1]['sku'], 'salmon')
        from strategy.buy_plan import valid_plan
        self.assertEqual(valid_plan(self.root, 20000)['id'], plan['id'])            # the saved plan passes the buyer's own check

    def test_live_mode_falls_back_to_the_single_shot_when_the_loop_plan_fails_a_gate(self):
        invented = dict(self.salmon, sources=[{'id': 'q3', 'excerpt': '손님이 하지 않은 말'}])
        unsearched = dict(self.salmon)   # never looked up, so it is not a candidate of q3/q4
        for bad in ([move(FINAL, targets=[invented])], [move(FINAL, targets=[unsearched])]):
            (self.root/'.local/analyst-state.json').unlink(missing_ok=True)
            result, record, plan, model = self.plan_with('live', bad+[move('write_note', targets=[self.target])])
            self.assertEqual((result['by'], result['skus']), ('single_shot', ['rice']))
            self.assertTrue(record['outcome'].startswith('invalid: ValueError'), record['outcome'])


if __name__ == '__main__': unittest.main()
