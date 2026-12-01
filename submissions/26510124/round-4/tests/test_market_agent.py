"""Market analyst: advice is bounded by the harness before it touches a price or a plan. No model, no network."""
import json
from pathlib import Path
import tempfile
import unittest

import market_agent
from market_agent import digest, accept, advice, state_path, PRICE_TTL
from stock_agent import prices, bounded, record, state_path as stock_path
from strategy.reactive import save
from strategy.sale_pricing import reviewed_terms
from strategy.buy_plan import market_pick, validate, demand_count, price_targets

NOW = 20000


def raw():
    def sale(seq, sku, grade, amount, shop, age=60): return {'seq': seq, 'kind': 'settle', 'ts': NOW-742-age, 'data': {'sku': sku, 'grade': grade, 'amount': amount, 'shop': shop}}
    ledger = [sale(i, 'rice', 'B', p, s) for i, (p, s) in enumerate([(11000, 'a'), (11200, 'b'), (17900, 'c'), (17900, 'c'), (17900, 'c'), (11900, 'a')], 1)]
    ledger += [sale(20+i, 'tofu', 'B', p, 'a') for i, p in enumerate((4000, 4200, 4400))]
    ledger += [sale(30, 'tofu', 'A', 9999, 'a'), sale(31, 'old', 'B', 5000, 'a', age=30000), sale(32, 'thin', 'B', 5000, 'a')]
    ledger += [{'seq': 40, 'kind': 'supply', 'ts': NOW-800, 'data': {'sku': 'tofu', 'qty': 1, 'total': 2500}},
               {'seq': 41, 'kind': 'expire', 'ts': NOW-800, 'data': {'skus': ['tofu'], 'units': ['x']}}]
    return {'observed_at': NOW, 'restock_received_at': NOW, 'raw': {'restock': {'round': 4, 'now': NOW-742}, 'ledger': ledger,
            'catalog': [{'sku': 'rice', 'name': '쌀 5kg', 'kind': 'food', 'category': '식품>곡물', 'list_price': 20900},
                        {'sku': 'tofu', 'name': '두부', 'kind': 'food', 'list_price': 6000},
                        {'sku': 'old', 'name': '옛날 상품', 'kind': 'food', 'list_price': 9000},
                        {'sku': 'thin', 'name': '한 번 팔린 것', 'kind': 'goods', 'list_price': 9000}]}}


DATA = {'units': [{'id': 'u1', 'sku': 'rice', 'grade': 'B', 'cost': 9000, 'available': True, 'supplied_at': NOW-742-7200, 'expires_at': NOW+900000}],
        'sales': [], 'catalog': {'rice': {'name': '쌀 5kg', 'list_price': 20900}}}
TERMS = {'u1': {'price_floor': 9800, 'opening_price': 11200}}


class MarketAgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)

    def test_digest_is_computed_numbers_not_other_shops_words(self):
        facts = digest(DATA, raw(), {'supply': {'rice': {'units': 178, 'shops': 29}}}, NOW, TERMS)
        unit = facts['stock'][0]
        self.assertEqual((unit['unit_id'], unit['price_floor'], unit['current_price'], unit['hours_in_stock']), ('u1', 9800, 11200, 2.0))
        self.assertEqual(unit['sales_6h_by_grade']['B'], {'n': 6, 'low': 11000, 'median': 11900, 'high3': 17900, 'max': 17900, 'shops_at_high': 1})
        self.assertEqual(unit['other_shops'], {'units': 178, 'shops': 29})
        market = {row['sku']: row for row in facts['market']}
        self.assertEqual(set(market), {'tofu', 'thin'}, 'held products and sales older than six market hours are left out')
        self.assertEqual((market['tofu']['wholesale_6h']['median'], market['tofu']['expired_units_6h']), (2500, 1))
        self.assertNotIn('shop', json.dumps(facts['market']).replace('shops', ''), 'no shop names or free text reach the model')

    def test_price_advice_is_clamped_and_expires(self):
        move = {'action': 'write_note', 'args': {'note': '쌀 상단 가격 시도', 'prices': [
            {'unit_id': 'u1', 'price': 17900, 'reason': '세 번째로 높은 정산가 17,900'}, {'unit_id': 'ghost', 'price': 1},
            {'unit_id': 'u1', 'price': '17900'}, 'garbage']}}
        chosen, wanted, note = accept(move, DATA, raw(), TERMS, NOW)
        self.assertEqual((chosen['u1']['price'], chosen['u1']['before'], wanted, note), (17900, 11200, [], '쌀 상단 가격 시도'))
        for asked, kept in ((999999, 20900), (1, 9800)):
            got, _, _ = accept({'args': {'prices': [{'unit_id': 'u1', 'price': asked, 'reason': 'x'}]}}, DATA, raw(), TERMS, NOW)
            self.assertEqual(got['u1']['price'], kept, 'never above list price, never under the cost floor')
        self.assertEqual(accept({'args': {'prices': [{'unit_id': 'u1', 'price': 17900}]}}, DATA, raw(), {'u1': dict(TERMS['u1'], clearance={})}, NOW)[0], {})
        save(stock_path(self.root), {'prices': chosen})
        self.assertEqual(prices(self.root, NOW+PRICE_TTL-1)['u1']['price'], 17900)
        self.assertEqual(prices(self.root, NOW+PRICE_TTL), {}, 'two missed cycles and the ordinary rule is back')
        self.assertEqual(prices(self.root, NOW-1), {})

    def test_fresh_advice_sets_the_selling_price_only_within_floor_list_and_identity(self):
        unit = DATA['units'][0]; config = {'price_review': {'enabled': False}}; terms = dict(TERMS['u1'])
        row = {'sku': 'rice', 'grade': 'B', 'price': 17900, 'at': NOW, 'expires': NOW+PRICE_TTL, 'reason': '상단'}
        priced = reviewed_terms(unit, dict(DATA, market_prices={'u1': row}), terms, config, NOW+60)
        self.assertEqual((priced['opening_price'], priced['price_floor'], priced['market_price']['ordinary_price']), (17900, 9800, 11200))
        for change, why in (({'grade': 'A'}, 'the unit dropped a grade since'), ({'sku': 'other'}, 'another product'),
                            ({'expires': NOW+30}, 'stale'), ({'price': 0}, 'not a price')):
            self.assertEqual(reviewed_terms(unit, dict(DATA, market_prices={'u1': dict(row, **change)}), terms, config, NOW+60)['opening_price'], 11200, why)
        self.assertEqual(reviewed_terms(unit, dict(DATA, market_prices={'u1': dict(row, price=5)}), terms, config, NOW+60)['opening_price'], 9800)
        self.assertEqual(reviewed_terms(unit, dict(DATA, market_prices={'u1': dict(row, price=99999)}), terms, config, NOW+60)['opening_price'], 20900)
        cleared = dict(terms, clearance={'stage': 'liquidation'})
        self.assertNotIn('market_price', reviewed_terms(unit, dict(DATA, market_prices={'u1': row}), cleared, config, NOW+60))

    def test_purchase_advice_gets_its_grade_and_price_from_the_ledger_and_one_slot_beside_the_eight(self):
        move = {'args': {'recommendations': [
            {'sku': 'tofu', 'reason': '두부는 4,200에 팔리고 도매는 2,500입니다.', 'expected_sale_price': 99999},
            {'sku': 'rice', 'reason': '이미 보유한 상품은 추천 대상이 아닙니다.'}, {'sku': 'thin', 'reason': '판매 기록이 한 건뿐인 상품입니다.'},
            {'sku': 'old', 'reason': '여섯 시간보다 오래된 판매뿐인 상품입니다.'}, {'sku': 'tofu', 'reason': '같은 상품을 두 번 추천했습니다.'},
            {'sku': 'nope', 'reason': '카탈로그에 없는 상품입니다.'}, {'sku': 'tofu', 'reason': '짧음'}]}}
        _, wanted, _ = accept(move, DATA, raw(), TERMS, NOW)
        self.assertEqual([(r['sku'], r['min_grade'], r['expected_sale_price'], r['sales_6h']) for r in wanted], [('tofu', 'B', 4200, 3)])
        save(state_path(self.root), {'advice': wanted})
        self.assertEqual(len(advice(self.root, NOW+60)), 1); self.assertEqual(advice(self.root, NOW+market_agent.ADVICE_TTL), [])
        costs = {'seller_bps': 100, 'seller_fixed': 210, 'storage_bps': 1200, 'gas_credits': 247}
        inputs = [{'id': 'q'+str(i), 'conversation': 'c'+str(i), 'at': NOW, 'text': '쌀 주세요', 'origin': 'received_a2a',
                   'candidates': [{'sku': 's'+str(i), 'list_price': 20000}]} for i in range(8)]
        own = price_targets([{'sku': 's'+str(i), 'qty': 1, 'min_grade': 'B', 'reason': '손님 문의', 'pricing': {'expected_sale_price': 5000, 'basis': 'x'},
                              'sources': [{'id': 'q'+str(i), 'excerpt': '쌀 주세요'}]} for i in range(8)], inputs, costs)
        pick, row = market_pick(wanted, own, inputs, costs, 150000, 'market-analyst')
        self.assertEqual((pick['sku'], pick['market_pick'], row['origin'], pick['pricing']['expected_sale_price']), ('tofu', True, 'market', 4200))
        validate(own+[pick], inputs+[row], 150000)                        # eight and one
        self.assertEqual(demand_count({'inputs': inputs+[row]}, pick, NOW), 0, 'advice is nobody\'s request')
        with self.assertRaises(ValueError): validate(own+[pick, dict(pick, sku='again')], inputs+[row], 150000)
        with self.assertRaises(ValueError): validate(own+[dict(own[0], sku='ninth')], inputs, 150000)
        with self.assertRaises(ValueError): validate([dict(own[0], market_pick=True)], inputs, 150000)   # a pick must rest on analyst advice
        self.assertEqual(market_pick(wanted, own+[pick], inputs, costs, 150000, 'x'), (None, None), 'already a target')
        self.assertEqual(market_pick(wanted, own, inputs, costs, sum(t['max_total_credits'] for t in own), 'x'), (None, None), 'no budget left')


class FakeModel:
    def __init__(self, *answers): self.answers, self.seen = list(answers), []
    def complete(self, messages, **kwargs):
        self.seen.append(messages[1]['content'])
        return json.dumps({'thought': 'fixture', 'action': 'write_note', 'args': self.answers.pop(0)}, ensure_ascii=False)


class StockAnalystTests(unittest.TestCase):
    """The stock analyst answers a proposal, hears one reply and decides; only its decision becomes the price."""
    def setUp(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        import stock_agent
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        (self.root/'.local').mkdir(); (self.root/'state/shop').mkdir(parents=True)
        self.stock_agent = stock_agent
        self.data = dict(DATA, observed_at=NOW, purchase_reconciliation={'checked_at': NOW},
                         sales=[{'status': 'settled', 'sku': 'rice', 'unit_id': 'gone', 'price': 11800, 'net_profit': 1300, 'purchase_cost': 9000, 'at': NOW-3600}],
                         units=DATA['units']+[{'id': 'u2', 'sku': 'tofu', 'grade': 'B', 'cost': 2500, 'available': True,
                                               'supplied_at': NOW-742-600, 'expires_at': NOW+400000}],
                         catalog={'rice': {'name': '쌀 5kg', 'list_price': 20900}, 'tofu': {'name': '두부', 'list_price': 6000}})
        save(self.root/'state/shop/evidence_raw.json', raw())
        self.proposal = {'id': 'p1', 'at': NOW, 'note': '쌀 상단 시도', 'prices': {
            'u1': {'sku': 'rice', 'grade': 'B', 'price': 17900, 'reason': '세 번째로 높은 정산가 17,900', 'before': 11200},
            'u2': {'sku': 'tofu', 'grade': 'B', 'price': 4400, 'reason': '최고가 4,400', 'before': 3900}}}
        save(market_agent.state_path(self.root), {'proposal': self.proposal})
        self.market = FakeModel(); self.woken = []
        owner = SimpleNamespace(root=self.root, agent={}, ctx={}, toolbox=SimpleNamespace(execution_lock=threading.RLock()),
                                minds={'market': SimpleNamespace(raw_model=self.market)}, wake_role=self.woken.append)
        self.me = SimpleNamespace(root=self.root, ctx={}, owner=owner, model=FakeModel())
        self.me.ask = lambda model, system, body, timeout=150: stock_agent.StockMind.ask(self.me, model, system, body, timeout)
        floors = {'u1': 9800, 'u2': 3000}
        for target, value in (('strategy.runtime.read_evidence', lambda *a: self.data), ('strategy.runtime.policy', lambda: {'shop': {}}),
                              ('strategy.runtime.inventory_seller_terms', lambda unit, data, cfg, now: {'price_floor': floors[unit['id']], 'opening_price': floors[unit['id']]+1400}),
                              ('stock_agent.time.time', lambda: NOW+5)):
            mock = patch(target, side_effect=value); mock.start(); self.addCleanup(mock.stop)

    def run_once(self): return self.stock_agent.StockMind.work(self.me)

    def test_agreement_takes_one_call_and_sets_the_price(self):
        self.me.model = FakeModel({'note': '둘 다 동의', 'decisions': [
            {'unit_id': 'u1', 'price': 17900, 'stance': 'agree', 'reason': '우리 쌀도 1시간 전 11,800에 바로 팔렸습니다.'},
            {'unit_id': 'u2', 'price': 4400, 'stance': 'agree', 'reason': '동의'}]})
        self.assertEqual(self.run_once(), {'status': 'decided', 'prices': {'u1': 17900, 'u2': 4400}, 'disputed': 0, 'replied': 0})
        self.assertEqual(self.market.seen, [], 'no dispute, no second opinion')
        self.assertEqual({u: r['price'] for u, r in prices(self.root, NOW+60).items()}, {'u1': 17900, 'u2': 4400})
        self.assertEqual(self.woken, ['marketing'])
        sent = json.loads(self.me.model.seen[0].split('\n', 1)[1])
        self.assertEqual([p['price'] for p in sent['market_proposals']], [17900, 4400])
        self.assertEqual(sent['stock'][0]['our_sales_of_this_product'][0]['price'], 11800)
        self.assertEqual(self.run_once()['status'], 'scheduled', 'a proposal is answered once')

    def test_counter_gets_one_reply_and_the_stock_analyst_has_the_last_word(self):
        self.me.model = FakeModel(
            {'note': '쌀은 너무 높음', 'decisions': [{'unit_id': 'u1', 'price': 12500, 'stance': 'counter', 'reason': '우리 쌀은 11,800에만 팔렸습니다.'},
                                              {'unit_id': 'u2', 'price': 4400, 'stance': 'agree', 'reason': '동의'}]},
            {'decisions': [{'unit_id': 'u1', 'price': 14900, 'reason': '절충합니다.'}, {'unit_id': 'u2', 'price': 1, 'reason': '합의된 것은 다시 열지 않음'}]})
        self.market.answers = [{'replies': [{'unit_id': 'u1', 'price': 15900, 'reason': '세 가게가 16,000 이상에 팔았습니다.'},
                                            {'unit_id': 'u2', 'price': 9999, 'reason': '다툼이 없던 단위'}]}]
        self.assertEqual(self.run_once(), {'status': 'decided', 'prices': {'u1': 14900, 'u2': 4400}, 'disputed': 1, 'replied': 1})
        talk = read_json(self.stock_agent.state_path(self.root))['talk']
        self.assertEqual([(len(talk[k])) for k in ('proposal', 'answer', 'reply', 'final')], [2, 2, 1, 2])
        self.assertEqual((talk['answer'][0]['stance'], talk['reply'][0]['price'], talk['final'][0]['price'], talk['final'][0]['stance']), ('counter', 15900, 14900, 'final'))
        disputed = json.loads(self.market.seen[0].split('\n', 1)[1])['disputed']
        self.assertEqual([(d['unit_id'], d['your_proposal'], d['stock_analyst_price']) for d in disputed], [('u1', 17900, 12500)])
        self.assertEqual(len(self.me.model.seen), 2); self.assertEqual(len(self.market.seen), 1)

    def test_decisions_are_bounded_and_work_without_the_market_analyst(self):
        market_agent.state_path(self.root).unlink()
        self.me.model = FakeModel({'note': '혼자 결정', 'decisions': [{'unit_id': 'u1', 'price': 5, 'reason': '싸게'}, {'unit_id': 'u2', 'price': 999999, 'reason': '비싸게'},
                                                                 {'unit_id': 'ghost', 'price': 100}, {'unit_id': 'u1', 'price': '1'}]})
        self.assertEqual(self.run_once()['prices'], {'u1': 9800, 'u2': 6000}, 'cost floor below, list price above')
        book = prices(self.root, NOW+60); self.assertEqual(book['u1']['stance'], 'own')
        self.assertEqual(prices(self.root, NOW+5+PRICE_TTL), {}, 'a decision lapses and the ordinary rule returns')
        # Later decisions are judged by what happened next.
        self.data['sales'].append({'status': 'settled', 'sku': 'tofu', 'unit_id': 'u2', 'price': 6000, 'at': NOW+900})
        state = read_json(self.stock_agent.state_path(self.root))
        outcome = record(self.data, raw(), state, {'u1': {'price_floor': 9800}}, NOW+1800, {})['earlier_decisions_and_results']
        self.assertEqual({o['sku']: o['result'] for o in outcome}, {'rice': 'still unsold', 'tofu': 'sold at 6000 after 15 min'})
        # Units held but none priceable yet (stale grade stamps after a start): wait, do not call it "no stock".
        from unittest.mock import patch
        save(self.stock_agent.state_path(self.root), dict(state, next_at=0)); self.me.model = FakeModel()
        with patch('strategy.runtime.inventory_seller_terms', side_effect=ValueError('grade observation exceeds 60s')):
            self.assertEqual(self.run_once()['status'], 'waiting_for_priceable_stock')
        self.assertEqual(read_json(self.stock_agent.state_path(self.root))['next_at'], 0, 'the round is not spent')
        self.data['purchase_reconciliation'] = None; self.me.model = FakeModel()
        save(self.stock_agent.state_path(self.root), dict(state, next_at=0))
        self.assertEqual(self.run_once()['status'], 'waiting_for_reconciled_observation')


class RoundTimingTests(unittest.TestCase):
    """Rounds run on the half hour; new stock starts one at once, restarts a running one and skips the next slot."""
    def setUp(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        (self.root/'.local').mkdir(); (self.root/'state/shop').mkdir(parents=True)
        self.clock = [3600*100+60]                                   # one minute past a slot
        self.data = dict(DATA, observed_at=NOW, purchase_reconciliation={'checked_at': NOW})
        save(self.root/'state/shop/evidence_raw.json', raw())
        self.woken = []; self.model = FakeModel()
        owner = SimpleNamespace(root=self.root, agent={'market_analyst': {'interval_seconds': 1800}}, ctx={},
                                toolbox=SimpleNamespace(execution_lock=threading.RLock()), minds={}, wake_role=self.woken.append)
        self.me = SimpleNamespace(root=self.root, ctx={}, owner=owner, model=self.model, wake_at=0)
        for target, value in (('strategy.runtime.read_evidence', lambda *a: self.data), ('strategy.runtime.policy', lambda: {'shop': {}}),
                              ('strategy.runtime.inventory_seller_terms', lambda unit, data, cfg, now: dict(TERMS['u1'])),
                              ('town_watch.refresh', lambda *a, **k: None), ('market_agent.time.time', lambda: self.clock[0])):
            mock = patch(target, side_effect=value); mock.start(); self.addCleanup(mock.stop)

    def round(self, **answer):
        self.model.answers.append(dict({'prices': [], 'recommendations': [], 'note': '유지'}, **answer))
        return market_agent.MarketMind.work(self.me)

    def state(self): return read_json(market_agent.state_path(self.root))

    def test_slots_new_stock_and_one_skip(self):
        self.assertEqual(market_agent.slot_after(3600*100+60), 3600*100+1800); self.assertEqual(market_agent.slot_after(3600*100+1800), 3600*101)
        self.assertEqual(market_agent.MarketMind.work(self.me)['status'], 'scheduled', 'the first start waits for its slot')
        self.assertEqual(self.model.seen, [])
        self.clock[0] = 3600*100+1800
        self.assertEqual(self.round()['status'], 'proposed'); self.assertEqual(self.woken, ['stock'])
        self.assertEqual(self.state()['next_at'], 3600*101)
        # Stock arrives at :40. The first observation only records what is held; the next new unit is an event.
        self.clock[0] = 3600*100+2400
        self.assertFalse(market_agent.note_stock(self.root, ['u1'], self.clock[0]))
        self.assertFalse(market_agent.note_stock(self.root, ['u1'], self.clock[0]), 'nothing new')
        self.assertTrue(market_agent.note_stock(self.root, ['u1', 'u9'], self.clock[0]))
        self.assertFalse(market_agent.note_stock(self.root, ['u9'], self.clock[0]+5), 'a sale is not an arrival')
        self.assertEqual(self.round()['status'], 'proposed'); self.assertEqual(self.state()['trigger'], 'new_stock')
        # :00 comes twenty minutes later and is skipped once; :30 runs again.
        self.clock[0] = 3600*101
        calls = len(self.model.seen)
        self.assertEqual(market_agent.MarketMind.work(self.me)['status'], 'skipped_after_stock_round'); self.assertEqual(len(self.model.seen), calls)
        self.assertEqual(market_agent.MarketMind.work(self.me)['status'], 'scheduled')
        self.clock[0] = 3600*101+1800
        self.assertEqual(self.round()['status'], 'proposed'); self.assertEqual(self.state()['trigger'], 'schedule')

    def test_stock_arriving_mid_round_drops_that_round_and_starts_again(self):
        market_agent.note_stock(self.root, ['u1'], self.clock[0])
        self.assertEqual(market_agent.MarketMind.work(self.me)['status'], 'scheduled')   # the start records its first slot
        self.clock[0] = 3600*100+1800
        real = self.model.complete
        def arrives_during_the_call(messages, **kwargs):
            market_agent.note_stock(self.root, ['u1', 'u9'], self.clock[0]+10)      # the reader sees new stock while Opus is thinking
            return real(messages, **kwargs)
        self.model.complete = arrives_during_the_call
        self.assertEqual(self.round(prices=[{'unit_id': 'u1', 'price': 17900, 'reason': '상단'}])['status'], 'restarted_for_new_stock')
        self.assertNotIn('proposal', self.state(), 'nothing from the dropped round is kept'); self.assertEqual(self.woken, [])
        self.model.complete = real; self.clock[0] += 30
        self.assertEqual(self.round()['status'], 'proposed'); self.assertEqual(self.state()['trigger'], 'new_stock')
        from stock_agent import superseded
        self.assertFalse(superseded(self.root, self.clock[0])); self.assertTrue(superseded(self.root, self.clock[0]-100))


def read_json(path): return json.loads(Path(path).read_text())


if __name__ == '__main__': unittest.main()
