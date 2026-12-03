"""Owner's price ladder: level per product, one step up on a quick sale, one down when unsold, analyst kept in range."""
import tempfile
from pathlib import Path
import unittest

from strategy.reactive import read
from strategy.runtime import inventory_seller_terms, policy
from strategy.price_ladder import band, step, levels, path
from customer_flow import named_price, offered_price
import test_clearance


class PriceLadderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        self.unit, self.data, self.now = test_clearance.ClearanceTests().sample(0)
        self.unit.update(available=True)
        self.data.update(observed_at=self.now, errors=[], units=[self.unit], catalog={'rice': {'list_price': 20000}},
                         purchase_reconciliation={'checked_at': self.now}, price_ladder={})
        self.config = policy()['shop']

    def terms(self, now=None):
        self.unit['grade_observed_at'] = now or self.now
        return inventory_seller_terms(self.unit, self.data, self.config, now or self.now)

    def observe(self, now):
        self.data['observed_at'] = self.data['purchase_reconciliation']['checked_at'] = now
        moves = step(self.root, self.data, now, self.config); self.data['price_ladder'] = levels(self.root)
        return moves

    def test_b_grade_food_opens_at_62_percent_of_list_and_other_stock_is_untouched(self):
        self.assertEqual(self.terms()['opening_price'], 12400)
        self.assertEqual(self.terms()['price_ladder'], {'percent': 62, 'low': 11400, 'high': 13400, 'ordinary_price': self.terms()['price_floor']})
        floor = {'price_floor': self.terms()['price_floor']}
        self.assertEqual(band(self.unit, self.data, floor, self.config), (11400, 12400, 13400, 62))
        for change in ({'grade': 'A'}, {'grade': 'C'}, {'kind': 'goods'}):
            self.assertIsNone(band(dict(self.unit, **change), self.data, floor, self.config))
        self.assertIsNone(band(self.unit, self.data, dict(floor, clearance={}), self.config))
        del self.data['price_ladder']; self.assertNotIn('price_ladder', self.terms())   # data without levels: rule not applied

    def test_cost_floor_wins_over_the_level(self):
        self.data['catalog']['rice']['list_price'] = 9000
        terms = self.terms(); self.assertEqual(terms['opening_price'], terms['price_floor'])
        self.assertGreater(terms['price_floor'], 9000*75//100)

    def test_quick_sale_moves_up_slow_stock_moves_down_within_50_to_75(self):
        self.assertEqual(self.observe(self.now), [])
        self.data['units'] = []; self.data['sales'] = [{'unit_id': 'u', 'status': 'settled', 'at': self.now+1800, 'sku': 'rice'}]
        moves = self.observe(self.now+1900)
        self.assertEqual([(m['from'], m['to'], m['why']) for m in moves], [(62, 67, 'sold_quickly')])
        self.assertEqual(self.observe(self.now+2000), [])                       # one sale counts once
        second = dict(self.unit, id='v'); self.data['units'] = [second]; self.unit = second
        self.observe(self.now+2100); self.assertEqual(self.terms(self.now+2100)['opening_price'], 13400)
        self.assertEqual(self.observe(self.now+2100+10799), [])
        self.assertEqual([(m['from'], m['to'], m['why']) for m in self.observe(self.now+2100+10800)], [(67, 62, 'unsold')])
        self.assertEqual(self.observe(self.now+2100+10800+10799), [])           # the next step waits another three hours
        for i in range(2, 8): self.observe(self.now+2100+10800*i)
        self.assertEqual(levels(self.root)['rice:B']['percent'], 50)
        self.assertEqual(len(read(path(self.root))['history']), 5)   # 62-67-62-57-52-50

    def test_slow_sale_and_unreconciled_observation_change_nothing(self):
        self.observe(self.now)
        self.data['units'] = []; self.data['sales'] = [{'unit_id': 'u', 'status': 'settled', 'at': self.now+1801, 'sku': 'rice'}]
        self.assertEqual(self.observe(self.now+1900), []); self.assertEqual(levels(self.root), {})
        self.data['units'] = [dict(self.unit, id='w')]; self.observe(self.now+2000)
        self.data['purchase_reconciliation']['checked_at'] = 1
        self.assertEqual(step(self.root, self.data, self.now+20000, self.config), [])

    def test_analyst_decision_is_kept_within_one_step_of_the_level(self):
        for asked, final in ((20000, 13400), (5000, 11400), (12900, 12900)):
            self.data['market_prices'] = {'u': {'sku': 'rice', 'grade': 'B', 'price': asked, 'at': self.now-1, 'expires': self.now+60}}
            self.assertEqual(self.terms()['opening_price'], final)

    def test_customer_named_price(self):
        self.assertEqual(named_price('방금 올리신 쌀 5kg B등급 11,800원짜리 실제 재고 있나요?'), 11800)
        self.assertEqual(named_price('그릭요거트 400g 2개, 1개만 7,462크레딧에 결제서 발급해 주세요.'), 7462)
        for text in ('쌀 5kg 재고 있나요? 24롤도요', '예산 20,000원 이내로 쌀 주세요', '쌀 11,800원, 김치 8,250원 맞나요?',
                     '수수료 포함 12,000원 맞나요?', None):
            self.assertIsNone(named_price(text))
        terms = [{'unit_id': 'u', 'price_floor': 9000}]; stock = [{'id': 'u', 'product': {'list_price': 20000}}]
        args = {'unit_id': 'u', 'price': 13000}
        self.assertEqual(offered_price('쌀 11,800원에 주세요', args, terms, stock), 11800)
        self.assertEqual(offered_price('쌀 14,000원이라고 보고 왔어요', args, terms, stock), 14000)
        self.assertEqual(offered_price('쌀 8,999원에 주세요', args, terms, stock), 13000)       # under the floor: our price stands
        self.assertEqual(offered_price('쌀 25,000원에 주세요', args, terms, stock), 13000)      # never above list
        self.assertEqual(offered_price('쌀 결제서 주세요', args, terms, stock), 13000)
        self.assertEqual(offered_price('쌀 11,800원에 주세요', args, [dict(terms[0], clearance={})], stock), 13000)


if __name__ == '__main__': unittest.main()
