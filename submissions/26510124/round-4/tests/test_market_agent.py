"""Market analyst: advice is bounded by the harness before it touches a price or a plan. No model, no network."""
import json
from pathlib import Path
import tempfile
import unittest

import market_agent
from market_agent import digest, accept, prices, advice, state_path, PRICE_TTL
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
        save(state_path(self.root), {'prices': chosen})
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


if __name__ == '__main__': unittest.main()
