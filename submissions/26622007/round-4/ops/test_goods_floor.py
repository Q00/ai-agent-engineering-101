"""owner-1202 nonfood3 (대표님 #759 지시 8번 후속): a non-food (goods) unit's sale floor follows goal (3)
(cost x (1 + 0.005 x hours held) + 210) / 0.96 for A, / 0.87 for B (C / 0.64, the same rule with its 35% refund), never under
the food floor (cost + 205 + 210 + max(300, 10%)) / 0.99, in the checkout, the inventory answer and both card tools; and a
tissue wait (휴지·화장지·티슈) meets the Kleenex SKU the market lists, never 휴지통 or 물티슈.
Run: python3 -I ops/test_goods_floor.py"""
import math
import unittest
from pathlib import Path

OPS = Path(__file__).resolve().parent
T = 1_800_000_000
KLEENEX = 'Ge7c7a1f6'
KNAME = '크리넥스 3겹 데코&소프트 와이드 35mX24롤'


def load(rel):
    ns = {'__name__': 'logic'}
    p = OPS / rel
    exec(compile(p.read_text(encoding='utf-8'), str(p), 'exec'), ns)
    return ns


def food_floor(c):
    return math.ceil((c + 205 + 210 + max(300, math.ceil(c * 0.10))) / 0.99)


def goal3(c, hours, keep):
    return math.ceil((c * (1 + 0.005 * hours) + 210) / keep)


def goods(grade='A', hours=24, cost=16020, unit='u-g1'):
    return {'unit': unit, 'sku': KLEENEX, 'name': KNAME, 'kind': 'goods', 'cost': cost, 'grade': grade,
            'supplied_at': T - hours * 3600, 'expires_at': None, 'cert': {'unit': unit, 'grade': grade}}


class Floors(unittest.TestCase):
    def setUp(self):
        self.pc = load('tools_src/private_checkout/logic.py')
        self.ci = load('tools_src/check_item_inventory/logic.py')

    def test_food_floor_is_unchanged(self):
        food = dict(goods(), kind='food')
        for f in (self.pc['floor_price'],):
            self.assertEqual(f(16020, False), food_floor(16020))
            self.assertEqual(f(16020, False, food, T), food_floor(16020))
        self.assertEqual(self.ci['floor'](16020), food_floor(16020))
        self.assertEqual(self.ci['floor'](16020, food, T), food_floor(16020))

    def test_goods_floor_follows_goal3_when_higher(self):
        for g, keep in (('A', 0.96), ('B', 0.87), ('C', 0.64)):
            u = goods(g, 24)
            want = max(food_floor(16020), goal3(16020, 24, keep))
            self.assertEqual(self.pc['floor_price'](16020, False, u, T), want, g)
            self.assertEqual(self.ci['floor'](16020, u, T), want, g)
        self.assertEqual(self.pc['floor_price'](16020, False, goods('A', 24), T), 18909)   # review M1: 18,909 at 24 h
        self.assertEqual(self.pc['floor_price'](16020, False, goods('B', 24), T), 20865)
        # fresh A: the goal (3) break-even 16,907 is under the food floor 18,220, which stays (never lower than before)
        self.assertEqual(self.pc['floor_price'](16020, False, goods('A', 0), T), 18220)

    def test_endgame_and_unknown_grade(self):
        self.assertEqual(self.pc['floor_price'](16020, True, goods('B', 24), T), math.ceil((205 + 210) / 0.99))
        u = dict(goods('A', 24), grade=None)
        self.assertEqual(self.pc['floor_price'](16020, False, u, T), max(food_floor(16020), goal3(16020, 24, 0.87)))

    def test_unit_floor_uses_the_goods_floor(self):
        self.assertEqual(self.pc['unit_floor'](goods('B', 24), False, T), 20865)


class Cards(unittest.TestCase):
    def test_write_shop_card_refuses_a_goods_price_under_its_floor(self):
        ns = load('tools_src/write_shop_card/logic.py')
        inv = {'units': [goods('B', 24)]}
        line, err = ns['stock_line']({KLEENEX: {'B': 20000}}, inv, 1400, T, None)
        self.assertIsNone(line)
        self.assertIn('20,865', err)
        line, err = ns['stock_line']({KLEENEX: {'B': 20865}}, inv, 1400, T, None)
        self.assertIsNone(err)
        food = dict(goods('B', 24), kind='food')
        line, err = ns['stock_line']({KLEENEX: {'B': 18220}}, {'units': [food]}, 1400, T, None)
        self.assertIsNone(err)

    # refresh_full_card: its forge test (tools_src/refresh_full_card/test.py) runs the card with a goods unit (B20,865)


class Shared(unittest.TestCase):
    def test_goods_floor_block_is_the_same_everywhere(self):
        blocks = set()
        for rel in ('tools_src/private_checkout/logic.py', 'tools_src/check_item_inventory/logic.py',
                    'tools_src/write_shop_card/logic.py', 'tools_src/refresh_full_card/logic.py', 'restock_shoutout/logic.py'):
            t = (OPS / rel).read_text(encoding='utf-8')
            blocks.add(t[t.index('# --- shared goods floor block'):t.index('# --- end shared goods floor block')])
        self.assertEqual(len(blocks), 1)

    def test_whole_hours_and_nested_cert(self):
        pc = load('tools_src/private_checkout/logic.py')
        u = goods('B', 24)
        self.assertEqual(pc['goods_floor'](u, T + 59 * 60), pc['goods_floor'](u, T))      # a floor shown now holds for the hour
        self.assertGreater(pc['goods_floor'](u, T + 3600), pc['goods_floor'](u, T))
        n = dict(u, supplied_at=None, cert={'cert': {'unit': 'u-g1', 'supplied_at': T - 24 * 3600}, 'sig': 'x'})
        self.assertEqual(pc['goods_floor'](n, T), pc['goods_floor'](u, T))


class Restock(unittest.TestCase):
    def setUp(self):
        self.rs = load('restock_shoutout/logic.py')
        self.rs['PC_LOGIC'] = str(OPS / 'tools_src/private_checkout/logic.py')

    def test_stock_floors_keep_the_goods_floor(self):
        st = self.rs['stock']({'units': [goods('B', 24)]}, KLEENEX, T)
        self.assertEqual(st['floors']['B'], 20865)
        self.assertEqual(st['floor'], 20865)
        food = dict(goods('B', 24), kind='food', expires_at=T + 86400)
        self.assertEqual(self.rs['stock']({'units': [food]}, KLEENEX, T)['floors']['B'], food_floor(16020))

    def test_regular_offer_never_under_the_goods_floor(self):
        pc = self.rs['_checkout']()
        pc['quotes_load'] = lambda path: {}
        pc['_quotes_path'] = lambda kit: 'none'
        pc['quote_prices'] = lambda q, sku, floors, now: {'B': 21000}
        pc['unit_now'] = lambda inv, unit: True
        inv = {'units': [goods('B', 24)]}
        off = self.rs['regular_offer'](None, inv, KLEENEX, T)
        self.assertIsNotNone(off)
        self.assertEqual(off['floor'], 20865)
        self.assertGreaterEqual(off['price'], 20865)


class TissueWait(unittest.TestCase):
    def setUp(self):
        self.rs = load('restock_shoutout/logic.py')
        self.cat = [{'sku': KLEENEX, 'kind': 'goods', 'name': KNAME},
                    {'sku': 'G15877e57', 'kind': 'goods', 'name': '[모던하우스] WOW 원터치 플라스틱 휴지통세트 2P 13L + 8L'},
                    {'sku': 'GEGG', 'kind': 'food', 'name': '[무항생제] 계란 30구'}]

    def test_stored_wants_without_skus_meet_kleenex(self):
        for key in ('휴지', '화장지', '티슈', '가정용 티슈', '두루마리 휴지', KLEENEX, '크리넥스'):
            self.assertTrue(self.rs['meets'](key, {}, KLEENEX, KNAME), key)
        for key in ('휴지통', '물티슈', '물 티슈', '세탁세제'):
            self.assertFalse(self.rs['meets'](key, {}, KLEENEX, KNAME), key)
        self.assertFalse(self.rs['meets']('휴지', {}, 'G15877e57', '[모던하우스] WOW 원터치 플라스틱 휴지통세트 2P 13L + 8L'))

    def test_new_wants_keep_the_kleenex_sku(self):
        self.assertEqual(self.rs['want_skus']('휴지', self.cat), [KLEENEX])
        self.assertEqual(self.rs['want_skus']('화장지', self.cat), [KLEENEX])
        self.assertEqual(self.rs['want_skus'](KLEENEX, self.cat), [KLEENEX])
        self.assertEqual(self.rs['want_skus']('계란', self.cat), ['GEGG'])          # food first, unchanged
        self.assertEqual(self.rs['want_skus']('물티슈', self.cat), [])
        self.assertEqual(self.rs['want_skus']('휴지통', self.cat), ['G15877e57'])  # a 휴지통 ask is the bin by its name
        self.assertTrue(self.rs['meets']('휴지', {'skus': self.rs['want_skus']('휴지', self.cat)}, KLEENEX, KNAME))


if __name__ == '__main__':
    unittest.main()
