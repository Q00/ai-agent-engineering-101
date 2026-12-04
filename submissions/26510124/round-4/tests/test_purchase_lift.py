"""Purchase caps follow the owner's shelf price: B-grade food by the ladder level, an A-grade lot by A-grade sales."""
import tempfile
from pathlib import Path
import unittest

from strategy.buy_plan import pricing_cap, pricing_context, price_targets, effective_targets, quote_targets, constrain
from strategy.reactive import save
from strategy.validation_batch import status
import test_pilot_pricing


class PurchaseLiftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        self.data = test_pilot_pricing.PricingTests().turnover_data()
        self.data.update(units=[], errors=[], service={'unresolved': []}, bootstrap={'checked_at': 2000}, launch={'spent_credits': 0}, sales=[])
        self.data['money']['pending_outgoing_wei'] = 0
        save(self.root/'agent.json', {'runtime': 'four-role-shop-v1', 'purchase_validation': {
            'enabled': True, 'mode': 'held-skus', 'max_held_skus': 5, 'max_units_per_sku': 1}})
        save(self.root/'state/shop/purchases.json', {})
        self.data['validation_batch'] = status(self.root, self.data, 2001)
        self.costs = pricing_context(self.data)
        inputs = [{'id': str(i), 'text': 'want products x y z', 'origin': 'inbox', 'conversation': str(i), 'at': 2000,
                   'candidates': [{'sku': 'x', 'list_price': 5000, 'kind': 'food'}, {'sku': 'y', 'list_price': 5000, 'kind': 'goods'},
                                  {'sku': 'z', 'list_price': 3000, 'kind': 'food'}]} for i in (1, 2)]
        targets = price_targets([{'sku': s, 'qty': 1, 'min_grade': 'B', 'reason': 'two inquiries',
            'pricing': {'expected_sale_price': 2300, 'basis': 'bounded fixture'},
            'sources': [{'id': r['id'], 'excerpt': 'products'} for r in inputs]} for s in ('x', 'y', 'z')], inputs, self.costs)
        self.plan = {'schema': 2, 'id': 'p', 'at': 2000, 'expires': 9200, 'baseline_spent': 0, 'baseline_purchases': [],
                     'budget': 150000, 'targets': targets, 'inputs': inputs, 'pricing_context': self.costs}
        save(self.root/'.local/buy-plan.json', self.plan)
        self.base = pricing_cap({'expected_sale_price': 2300, 'basis': 'b'}, self.costs)

    def by_sku(self, targets): return {t['sku']: t for t in targets}

    def sales(self, grade, amounts):
        save(self.root/'state/shop/evidence_raw.json', {'observed_at': 2000, 'restock_received_at': 2000,
            'raw': {'restock': {'round': 4, 'now': 1000}, 'ledger': [
                {'seq': i+1, 'kind': 'settle', 'ts': 990+i, 'data': {'sku': 'x', 'grade': grade, 'amount': a, 'shop': 's'+str(i % 2)}}
                for i, a in enumerate(amounts)]}})

    def quote(self, grade, sku='x'): return {'sku': sku, 'response': {'quote': 'q', 'total': 2400, 'units': [{'sku': sku, 'grade': grade}]}}

    def test_without_the_ladder_in_the_data_nothing_changes(self):
        self.assertEqual(effective_targets(self.plan, self.data), self.plan['targets'])
        self.sales('A', (4000, 4100, 4200))
        self.assertEqual(quote_targets(self.root, self.plan, self.data, self.quote('A'), 2001), self.plan['targets'])

    def test_b_grade_food_is_capped_from_the_ladder_price_and_goods_stay(self):
        self.data['price_ladder'] = {}
        live = self.by_sku(effective_targets(self.plan, self.data))
        self.assertEqual(live['x']['pricing']['expected_sale_price'], 3100)            # 62% of 5,000
        self.assertEqual(live['x']['pricing']['analyst_expected_sale_price'], 2300)
        self.assertEqual(live['x']['max_total_credits'], pricing_cap({'expected_sale_price': 3100, 'basis': 'b'}, self.costs))
        self.assertGreater(live['x']['max_total_credits'], self.base)
        self.assertEqual(live['y']['max_total_credits'], self.base, 'goods are outside the ladder')
        self.assertEqual(live['z']['pricing']['expected_sale_price'], 2300, '62% of 3,000 is below the analyst estimate')
        self.data['price_ladder'] = {'x:B': {'percent': 67}}
        self.assertEqual(self.by_sku(effective_targets(self.plan, self.data))['x']['pricing']['expected_sale_price'], 3350)
        self.plan['targets'][0]['scarcity'] = {'units': 0}
        self.assertEqual(self.by_sku(effective_targets(self.plan, self.data))['x']['pricing']['expected_sale_price'], 2300,
                         'a town-scarcity target keeps its own cap')
        self.assertEqual(self.plan['targets'][0]['max_total_credits'], self.base, 'the stored plan is never rewritten')

    def test_an_a_grade_lot_is_judged_by_recent_a_grade_sales(self):
        self.data['price_ladder'] = {}
        self.sales('A', (4000, 4100, 4200))
        live = self.by_sku(quote_targets(self.root, self.plan, self.data, self.quote('A'), 2001))
        self.assertEqual(live['x']['pricing']['expected_sale_price'], 4100)
        self.assertEqual(live['x']['pricing']['lifted_by'], 'recent A-grade sales')
        self.assertEqual(live['x']['max_total_credits'], pricing_cap({'expected_sale_price': 4100, 'basis': 'b'}, self.costs))
        self.assertEqual(self.by_sku(quote_targets(self.root, self.plan, self.data, self.quote('B'), 2001))['x']['pricing']['expected_sale_price'], 3100)
        self.sales('B', (4000, 4100, 4200))     # no A-grade sale on record: the lot keeps the B-grade numbers
        self.assertEqual(self.by_sku(quote_targets(self.root, self.plan, self.data, self.quote('A'), 2001))['x']['pricing']['expected_sale_price'], 3100)
        self.sales('A', (9000, 9000, 9000))     # never above list price
        self.assertEqual(self.by_sku(quote_targets(self.root, self.plan, self.data, self.quote('A'), 2001))['x']['pricing']['expected_sale_price'], 5000)

    def test_a_quoted_lot_is_capped_from_what_this_shop_itself_was_paid(self):
        self.data['price_ladder'] = {}
        def price(grade, sku='x'): return self.by_sku(quote_targets(self.root, self.plan, self.data, self.quote(grade, sku), 2001))[sku]['pricing']
        self.sales('B', (3900, 3600, 3800, 4400))                       # s0 sold at 3,900 and 3,800; s1 at 3,600 and 4,400
        self.assertEqual(price('B')['expected_sale_price'], 3100, 'no record of which addresses are ours: nothing changes')
        save(self.root/'.local/ledger-archive.json', {'urls': ['s0']})
        self.assertEqual(price('B')['expected_sale_price'], 3100, 'two own sales are not enough')
        save(self.root/'.local/ledger-archive.json', {'urls': ['s0', 's1/']})
        self.assertEqual(price('B')['expected_sale_price'], 3800, 'lower median of four own sales')
        self.assertEqual(price('B')['lifted_by'], 'own sales at grade B')
        self.assertEqual(price('A')['expected_sale_price'], 3100, 'B-grade sales say nothing about an A-grade lot')
        self.sales('B', (2500, 2600, 2700)); self.assertEqual(price('B')['expected_sale_price'], 3100, 'own sales below the ladder never lower the cap')
        self.sales('B', (9000, 9000, 9000)); self.assertEqual(price('B')['expected_sale_price'], 5000, 'never above list price')
        self.assertEqual(self.plan['targets'][0]['pricing']['expected_sale_price'], 2300, 'the stored plan is never rewritten')

    def test_the_signer_budget_follows_the_lifted_cap_and_still_needs_five_percent_profit(self):
        self.data['price_ladder'] = {}
        def run(reference, total):
            self.data['catalog'] = {'x': {'estimate_basis': {'quote': 'q', 'reference_price': reference}}}
            quote = self.quote('B'); quote['response']['total'] = total
            return constrain(self.root, {'inventory_analysis': {'max_supply_total_credits': 150000, 'max_new_stock_cost_credits': 150000,
                                                               'max_units_per_run': 5}, 'purchase_handoff': {'quote': quote}}, self.data, 2001)
        lifted = pricing_cap({'expected_sale_price': 3100, 'basis': 'b'}, self.costs)
        result = run(3100, lifted)
        self.assertEqual(result['inventory_analysis']['max_supply_total_credits'], lifted)
        self.assertEqual(result['purchase_profit_check']['status'], 'within_cap')
        self.assertEqual(next(t for t in result['analyst_plan']['targets'] if t['sku'] == 'x')['max_total_credits'], lifted)
        low = run(2300, lifted)                 # recent public sales are lower than the ladder: the lower number rules
        self.assertEqual(low['inventory_analysis']['max_supply_total_credits'], self.base)
        self.assertEqual(low['purchase_profit_check']['status'], 'rejected')


if __name__ == '__main__': unittest.main()
