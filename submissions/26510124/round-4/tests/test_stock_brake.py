"""Stock brakes: pure rules on synthetic holdings and sale history; no market or wallet."""
import json
from pathlib import Path
import tempfile
import unittest

from strategy.stock_brake import problem, check, load, STOCK_LIMIT

H = 3600


def state(held=(), sales=None, asked=(), kinds=None, held_hours=0.5, stale=()):
    return {'held': [{'sku': s, 'kind': 'food', 'supplied_at': 100*H-held_hours*H} for s in held], 'sales': sales or {},
            'asked': set(asked), 'market_now': 100*H, 'kinds': kinds or {}, 'stale': set(stale)}


def sold(*rows):   # (hours ago, minutes held, lost a grade)
    return sorted(({'at': 100*H-ago*H, 'hold': minutes*60, 'lost_grade': lost} for ago, minutes, lost in rows), key=lambda s: s['at'])


class StockBrakeTests(unittest.TestCase):
    def test_full_stock_stops_every_purchase(self):
        proven = {'rice': sold((1, 30, False), (2, 30, False))}
        self.assertEqual(problem(state(['x']*STOCK_LIMIT, proven), 'rice', 'food'), 'brake_stock_full')
        self.assertIsNone(problem(state(['rice2']*(STOCK_LIMIT-1), dict(proven, rice2=sold((1, 30, False)))), 'rice', 'food'))

    def test_second_unit_only_of_a_product_that_sells_fast(self):
        fast = {'tissue': sold((5, 60, False), (3, 70, False), (1, 55, False))}
        slow = {'egg': sold((5, 200, False), (3, 180, False), (1, 150, False))}
        once = {'rice': sold((1, 30, False))}
        self.assertIsNone(problem(state(['tissue'], fast), 'tissue', 'goods'))
        # 2026-12-08 live data: two tissue packs had sat 10 and 15 hours and a third would still have been bought.
        self.assertEqual(problem(state(['tissue'], fast, held_hours=10), 'tissue', 'goods'), 'brake_same_product_held')
        self.assertEqual(problem(state(['egg'], slow), 'egg', 'food'), 'brake_same_product_held')
        self.assertEqual(problem(state(['rice'], once), 'rice', 'food'), 'brake_same_product_held')
        self.assertIsNone(problem(state([], slow), 'egg', 'food'))   # nothing held: an ordinary seller may be bought

    def test_product_whose_last_sale_was_slow_or_downgraded_is_not_rebought_for_three_days(self):
        self.assertEqual(problem(state([], {'strips': sold((10, 1241, False))}), 'strips', 'food'), 'brake_slow_product')
        self.assertEqual(problem(state([], {'yogurt': sold((10, 100, True))}), 'yogurt', 'food'), 'brake_slow_product')
        self.assertIsNone(problem(state([], {'strips': sold((80, 1241, False))}), 'strips', 'food') and None)
        self.assertEqual(problem(state([], {'strips': sold((80, 1241, False))}, kinds={'strips': 'food'}), 'strips'), None)
        self.assertIsNone(problem(state([], {'rice': sold((30, 900, False), (2, 40, False))}), 'rice', 'food'))   # the LAST sale decides
        # Never sold at all: a unit that sat past six hours (or expired) blocks the product, not only a slow sale.
        self.assertEqual(problem(state([], stale=['sidedish']), 'sidedish', 'food'), 'brake_slow_product')

    def test_untested_products_one_at_a_time_and_goods_need_a_customer_inquiry(self):
        proven = {'rice': sold((1, 30, False))}
        self.assertIsNone(problem(state(['rice'], proven), 'tofu', 'food'))
        self.assertEqual(problem(state(['sidedish'], proven), 'tofu', 'food'), 'brake_untested_in_stock')
        self.assertEqual(problem(state([], proven), 'pan', 'goods'), 'brake_untested_goods_no_inquiry')
        self.assertIsNone(problem(state([], proven, asked=['pan']), 'pan', 'goods'))
        self.assertEqual(problem(state([], proven), 'unknown-kind'), 'brake_untested_goods_no_inquiry')   # unknown kind is not food

    def test_files_are_read_and_unknown_holdings_stop_buying(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIn('could not be read', check(root, 'rice'))
            for folder in ('state/shop', '.local'): (root/folder).mkdir(parents=True)
            shop = 'https://shop.invalid'
            (root/'.local/ledger-archive.json').write_text(json.dumps({'urls': [shop]}))
            (root/'state/shop/evidence.json').write_text(json.dumps({'units': [{'id': 'u9', 'sku': 'rice', 'kind': 'food', 'supplied_at': 9000}],
                                                                     'catalog': {'pan': {'kind': 'goods'}, 'tofu': {'kind': 'food'}}}))
            (root/'state/shop/purchases.json').write_text(json.dumps({'a': {'status': 'confirmed', 'result': {'units': [
                {'unit': 'u1', 'sku': 'rice', 'grade': 'B', 'supplied_at': 1000}]}}}))
            (root/'state/shop/evidence_raw.json').write_text(json.dumps({'raw': {'ledger': [
                {'kind': 'settle', 'ts': 2800, 'data': {'unit': 'u1', 'shop': shop+'/', 'grade': 'B', 'amount': 100}},
                {'kind': 'settle', 'ts': 9500, 'data': {'unit': 'other', 'shop': 'https://else.invalid', 'grade': 'B', 'amount': 100}}]}}))
            (root/'.local/buy-plan.json').write_text(json.dumps({'targets': [
                {'sku': 'pan', 'sources': [{'id': 'm12ab', 'excerpt': 'pan?'}]}, {'sku': 'pot', 'sources': [{'id': 'town:kim', 'excerpt': 'pot'}]}]}))
            loaded = load(root)
            self.assertEqual(loaded['sales']['rice'][0]['hold'], 1800); self.assertEqual(loaded['asked'], {'pan'})
            self.assertEqual(loaded['stale'], set())
            self.assertIn('already in stock', check(root, 'rice'))
            self.assertIsNone(check(root, 'pan')); self.assertIsNone(check(root, 'tofu'))
            self.assertIn('direct customer inquiry', check(root, 'pot'))


if __name__ == '__main__': unittest.main()
