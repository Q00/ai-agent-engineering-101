"""Buy gates outside the owner's minimum list (대표님 11/25 02:25 list, 11/26 09:3x "병신같은 가드 넣지 말라고",
11/26 09:35 "라운드 종료시간은 고려하지마"); audit review/W-20261124-1650-AXRound4준비/purchase-gate-audit-1127.md D-1..D-5.
Allowed: class kit limits, food or goods (대표님 12/01 #759: 잘 팔리는 비식품도), expected sale > cost + fees, 3 items a window / 4 each, same-quote re-confirm.
Market facts (supply window closed, 429, balance) are not gates.
Run from ops/: ~/ax-round4-venv/bin/python -m unittest -q test_buy_gates"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def goal():
    return json.loads((HERE.parent / 'agent.json').read_text(encoding='utf-8'))['goal']


class GoalHasNoStockOrEndGate(unittest.TestCase):
    """D-2, D-3: goal sentences that act as a total-stock cap or an end-time rule."""

    def test_no_stock_cap_sentences(self):
        g = goal()
        # 11/27 17:30 (#13855): the per-SKU refill (cover - held of that SKU; cover = 6 h of our 24 h sales since 19:1x) is back as a judgment; a total-stock cap stays out
        for s in ('재고만 쌓아 두거나', '유통기한 안에 팔 수 있는 양만 산다', '유통기한 안에 팔 수 있는 양까지', '재고 총개수가',
                  '총재고'):
            self.assertNotIn(s, g)

    def test_no_end_time_rules(self):
        g = goal()
        for s in ('종료 24시간', '24시간 전부터', '6시간 전부터', '마지막 6시간', '종료 시각을 알게 되면',
                  '종료 시각은 /rules', '종료 시각이 공지되지 않았으면', "notes의 'R4 종료 시각' 줄"):
            self.assertNotIn(s, g)

    def test_food_is_not_six_words(self):
        self.assertNotIn('식품 필수품(생수, 우유, 쌀, 계란, 면, 과일)만 둔다', goal())

    def test_owner_minimum_list_kept(self):
        g = goal()
        for s in ('품목당 최대 8개', '한 창 최대 3품목', '실제로 팔리는 값으로 팔아도 남지 않으면 사지 않는다',
                  '손님이 찾은 품목은 다른 규격 재고가 있어도 그것만으로 매입을 멈추지 않는다', '있는 품목을 바로 산다'):
            self.assertIn(s, g)

    def test_buy_follows_demand(self):
        """11/27 17:30 대표님 #13855 '제대로 해 파산하겠다': 16:06~17:30 매입 203,438 vs 판매 15,516. The goal told the shop
        to ignore sales speed and stock and to fill 3 items a window; it bought for one ask 2~4 lots and market best
        sellers it already held. Now: one unit per customer who asked, refill = cover (our next 6 h of 24 h sales) - held per SKU, the
        3 x 4 is a ceiling, a window without demand is skipped. No amount cap, no total-stock cap, no end time."""
        g = goal()
        self.assertNotIn('판매 속도와 지금 가진 재고는 참고만 하고 매입을 멈추거나 줄이는 이유로 쓰지 않는다', g)
        # review I2: no push to spend every sale on buying again
        self.assertNotIn('판 돈은 바로 다시 매입에 돌려 회전시킨다', g)
        self.assertIn('공급 창이 열리면 근거(손님 문의·우리 판매) 있는 품목을 바로 산다', g)
        for s in ('채울 목표가 아니다', '근거 있는 품목이 없으면 그 창은 사지 않고', '1명 1개, 2명 2개, 3명 이상 3~4개',
                  'food_candidates refill의 qty', '1개만 시험으로', '일반 두부를 찾은 손님에게 멸균 실큰두부'):
            self.assertIn(s, g)
        self.assertNotIn('객단가 1만 이상(우유 묶음, 쌀, 계란 30구 이상 등)을 우선한다', g)
        for s in ('50만', '500,000', '현금 하한', '일일 상한'):
            self.assertNotIn(s, g)


class BestSellersDoesNotStopBuying(unittest.TestCase):
    """D-1: best_sellers buy_qty was 0 whenever data was stale and its note said 0이면 사지 않음."""

    def setUp(self):
        import best_sellers as bs
        from test_best_sellers import ledger, CATALOG, NOW, H
        self.bs, self.NOW, self.H = bs, NOW, H
        self.data = bs.build_data(ledger(), CATALOG, now=NOW, keep_hours=24)
        self.data.update(stock_as_of=NOW, ledger_as_of=NOW, sku_stock={'water': [3, 2, 0]}, stock_unconfirmed=[])

    def test_note_and_description_do_not_say_zero_means_no_buy(self):
        out = self.bs.rank({}, self.data, now=self.NOW)
        self.assertNotIn('사지 않', out['note'])
        self.assertIn('참고', out['note'])
        self.assertIn('매입을 막는 이유가 아니', out['note'])
        forge_src = (HERE / 'best_sellers_forge.py').read_text(encoding='utf-8')
        self.assertNotIn('0이면 사지', forge_src)
        self.assertNotIn('0이면 사지', (HERE / 'best_sellers.py').read_text(encoding='utf-8'))

    def test_stale_data_still_gives_a_reference_quantity(self):
        stale = dict(self.data, stock_as_of=self.NOW - 30 * self.H)      # old stock snapshot: stale
        out = self.bs.rank({}, stale, now=self.NOW)
        self.assertTrue(out['stale'])
        water = out['items'][0]
        self.assertEqual(water['sku'], 'water')
        self.assertGreater(water['buy_qty'], 0)                      # not forced to 0
        self.assertLessEqual(water['buy_qty'], 4)
        self.assertEqual(water['buy_qty_basis'], 'no_stock_data')

    def test_unconfirmed_stock_still_gives_a_reference_quantity(self):
        data = dict(self.data, stock_unconfirmed=['water'])
        water = self.bs.rank({}, data, now=self.NOW)['items'][0]
        self.assertGreater(water['buy_qty'], 0)
        self.assertEqual(water['buy_qty_basis'], 'no_stock_data')

    def test_fresh_data_quantity_unchanged(self):
        water = self.bs.rank({'horizon_hours': 4, 'own_stock': {'water': 1}}, self.data, now=self.NOW)['items'][0]
        self.assertEqual(water['buy_qty'], 1)                         # same as test_best_sellers
        self.assertEqual(water['buy_qty_basis'], 'stock')

    def test_real_cache_forges_under_the_size_limit(self):
        import runpy
        move = runpy.run_path(str(HERE / 'best_sellers_forge.py'))['forge_move'](str(HERE / 'best_sellers_data.json'))
        logic = move['args']['logic']
        self.assertLess(len(logic), 40_000)
        self.assertNotIn('0이면 사지', logic + move['args']['description'])
        compile(logic, 'logic.py', 'exec')


class BuyFoodLotHasNoOwnPayCap(unittest.TestCase):
    """D-5: 1회 50만 was our own permission.pay_limit (class kit: DEFAULT_PAY_LIMIT 200,000 "unless permission.pay_limit
    says otherwise"; Round 4 has no hard_limits file). It goes; the kit still needs a number, so it is the 5,000,000
    starting balance and the balance check (a market fact) is what bounds a lot. The 1 h expiry refusal stays."""

    def logic(self):
        return (HERE / 'tools_src/buy_food_lot/logic.py').read_text(encoding='utf-8')

    def test_no_500k_refusal(self):
        self.assertNotIn('500000 * 10 ** 15', self.logic())
        self.assertNotIn('500,000 tool limit', self.logic())

    def test_permission_pay_limit_is_the_starting_balance(self):
        import install_tools
        self.assertEqual(install_tools.TOOLS['buy_food_lot'][1]['pay_limit'], 5000000)
        self.assertIn('PAY_LIMIT = 5000000', self.logic())

    def test_one_hour_expiry_refusal_kept(self):
        self.assertIn('HOLD_HOURS = 1 ', self.logic())
        self.assertIn('a unit expires within', self.logic())


class FoodCandidatesAreAllFood(unittest.TestCase):
    """D-4: candidates were only foods whose name/category had one of six words and list price > 3,000."""

    def test_no_word_or_price_filter(self):
        src = (HERE / 'tools_src/food_candidates/logic.py').read_text(encoding='utf-8')
        self.assertNotIn('if not any(w in text for w in wanted): continue', src)
        self.assertNotIn('p <= 3000', src)


class StaleSalesDataDoesNotStopAllowedBuys(unittest.TestCase):
    """감독 11/27 16:00 ax-purchase-guard-recurrence: with old or missing sales data, a buy the owner's list allows
    (customer-asked food) must still be offered, and buy_food_lot's break-even ceiling must stay. Old data may only
    leave refill empty; it never removes an asked item or changes its qty."""
    H = 3600

    def food_candidates(self, sales_path):
        from runpy import run_path
        g = run_path(str(HERE / 'tools_src/food_candidates/logic.py'))['run'].__globals__   # run_path returns a copy
        now = g['_clock']()
        cat = [{'sku': 'G-ramen', 'kind': 'food', 'name': '농심 신라면 120g 5개입', 'category': '식품>면>라면',
                'list_price': 4500, 'shelf_hours': 400},
               {'sku': 'G-egg', 'kind': 'food', 'name': '무항생제 계란 20구', 'category': '식품>계란',
                'list_price': 12000, 'shelf_hours': 168}]
        inv = {'balance': 2900000, 'restock': {'open': True}, 'units': [{'unit': 'u1', 'sku': 'G-egg'}]}
        lost = [{'ts': now - 600, 'customer': 'a', 'item': '라면', 'reason': '재고없음', 'grade_stock': '재고 0'},
                {'ts': now - 300, 'customer': 'b', 'item': '라면', 'reason': '재고없음', 'grade_stock': '재고 0'}]
        g['fetch'] = lambda base, token: (cat, {'surge': []}, inv)
        g['read_lost'] = lambda path=None: lost
        g['market_sold'] = lambda path=None: {}                        # market sales cache missing too
        real = g['_own_sold_real']
        g['own_sold'] = lambda path=None, now=None: real(sales_path, now)

        class K:
            market, testing = 'https://market.example', True
            def token(self, role): return 'offline'
        return g['run']({}, K()), now

    def check_asked_still_offered(self, r, refill=()):
        asked = r['customer_asked_out_of_stock']
        self.assertIsInstance(asked, list, asked)
        ramen = [e for e in asked if 'G-ramen' in [o.get('sku') for o in e.get('buy_options') or []]]
        self.assertEqual(len(ramen), 1, asked)
        self.assertEqual(ramen[0].get('customers'), 2, ramen[0])                    # 2 customers -> 2, as with fresh data
        self.assertEqual([x['sku'] for x in r['refill']], list(refill))          # only fresh rows count; old ones are no stop
        self.assertIn('표시는 매입을 막지 않는다', r['note'])
        self.assertTrue({'G-ramen', 'G-egg'} <= {x['sku'] for x in r['candidates']}, r['candidates'])
        for s in ('stale', '판매 자료', '오래', '갱신 전'):
            self.assertNotIn(s, r['note'])

    def test_old_sales_file_keeps_asked_buys(self):
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix='.jsonl')
        try:
            now = __import__('time').time()
            with os.fdopen(fd, 'w', encoding='utf-8') as f:                   # last sale 30 h ago: older than the window
                for i in range(5):
                    f.write(json.dumps({'ts': now - 30 * self.H - i, 'sku': 'G-egg', 'unit': 'old%d' % i}) + '\n')
            r, _ = self.food_candidates(path)
            self.check_asked_still_offered(r)
            with open(path, 'a', encoding='utf-8') as f:            # control: the file is the one read; a fresh sale counts
                for i in range(4):
                    f.write(json.dumps({'ts': now - self.H - i, 'sku': 'G-egg', 'unit': 'new%d' % i}) + '\n')
            r, _ = self.food_candidates(path)
            self.check_asked_still_offered(r, refill=['G-egg'])
            self.assertEqual(r['refill'][0]['sold_24h'], 4, r['refill'])
        finally:
            os.unlink(path)

    def test_missing_sales_file_keeps_asked_buys(self):
        r, _ = self.food_candidates(str(HERE / 'no-such-sales.jsonl'))
        self.check_asked_still_offered(r)

    def test_buy_ceiling_leaves_the_sale_profit(self):
        """11/30 (대표님 #14522 "좀 남기자"): a unit is bought only at a cost that leaves max(300, 10% of cost) over
        break-even at the expected sale price, the same profit the sale floor keeps; no profit, no buy."""
        from runpy import run_path
        wp = run_path(str(HERE / 'tools_src/buy_food_lot/logic.py'))['with_profit']
        self.assertAlmostEqual(wp(10000), 10000 / 1.10)          # 9,091: + 10% (909) = break-even (margin-2040: 8% -> 10%)
        self.assertEqual(wp(3000), 2700)                         # 300 is more than 10% of 2,700
        self.assertLess(wp(250), 0)                              # break-even under the minimum profit: refused

    def test_buy_food_lot_ceiling_ignores_stale_demand(self):
        """buy_food_lot asks price_ceiling with unsold=0, so a missing or expired demand cache (price_demand) is never
        read: the break-even ceiling stays and no '갱신 전 거래 금지' refusal comes back."""
        import os, time
        from runpy import run_path
        cwd = os.getcwd()
        os.chdir(HERE.parent)                                    # buy_food_lot reads ops/price_ceiling.py from the round dir
        try:
            g = run_path(str(HERE / 'tools_src/buy_food_lot/logic.py'))['break_even'].__globals__
            real_run_path = g['run_path']
            calls, loaded = [], []

            def stale_demand():
                calls.append(1)
                raise OSError('demand cache expired')

            def run_path_stale(path, *a, **k):
                mod = real_run_path(path, *a, **k)
                if path.endswith('price_ceiling.py'):
                    loaded.append(path)
                    mod['quote'].__globals__['_demand_module'] = stale_demand
                return mod
            g['run_path'] = run_path_stale
            pc = real_run_path(str(HERE / 'price_ceiling.py'))
            sku, item = max(((s, v) for s, v in pc['DATA']['items'].items()
                             if v[1] == 'food' and v[5] and v[3] and v[3] > 48), key=lambda sv: (sv[1][5], sv[0]))
            now = time.time()
            goods = int(item[5] * 0.3) * 2                       # 2 units at 30% of the median paid price
            quote = {'goods': goods, 'storage': 0, 'forum_fees': 0,
                     'units': [{'expires_at': now + 40 * self.H}, {'expires_at': now + 40 * self.H}]}
            ceiling, source = g['break_even'](sku, 2, quote, item[2], now)
            self.assertEqual(source, 'price_ceiling + profit')   # 11/30 #14522: ceiling leaves max(300, 8%) profit
            self.assertGreater(ceiling, goods)
            self.assertTrue(loaded)                              # break_even went through the patched loader
            self.assertEqual(calls, [])                          # the demand cache was never consulted
        finally:
            os.chdir(cwd)

    def test_goal_says_stale_is_not_a_stop(self):
        g = goal()
        self.assertIn('best_sellers의 stale·live_error·buy_qty는 매입을 멈추는 이유로 쓰지 않는다', g)
        self.assertIn('재고 총개수와 라운드 종료 시각은 판단 조건이 아니다', g)


class BuyPriceKnowsGradeAndTimeLeft(unittest.TestCase):
    """owner-2215 (11/30, 대표님 19:18 "좀 남기자"): buy_food_lot priced every unit at the SKU's all-grade median, so a C
    unit or one about to turn C was bought as if it sold at the B price (our C sold at 0.73 of B, median of 12 SKUs);
    13 of 21 units bought 19:15-21:10 did not sell, nearly all C or short-dated. The expected sale price now takes the
    grade the unit will have when it is likely to sell (our median time to sale by grade) and our own sales of that SKU
    and grade; no new refusal rule, the profit floor (with_profit) is unchanged."""
    H = 3600

    def setUp(self):
        import os, tempfile
        from runpy import run_path
        self.cwd = os.getcwd()
        os.chdir(HERE.parent)
        self.g = run_path(str(HERE / 'tools_src/buy_food_lot/logic.py'))['break_even'].__globals__
        pc = run_path(str(HERE / 'price_ceiling.py'))
        self.sku, self.item = max(((s, v) for s, v in pc['DATA']['items'].items()
                                   if v[1] == 'food' and v[5] and v[3] and v[3] >= 48), key=lambda sv: (sv[1][5], sv[0]))
        fd, self.sales = tempfile.mkstemp(suffix='.jsonl')
        os.close(fd)
        self.g['SALES_PATH'] = self.sales                # no sales of ours unless a test writes some

    def tearDown(self):
        import os
        os.unlink(self.sales)
        os.chdir(self.cwd)

    def unit(self, share, now, grade=None):
        u = {'expires_at': now + self.item[3] * share * self.H}
        if grade:
            u['grade'] = grade
        return u

    def ceiling(self, units, now, goods=1):
        return self.g['break_even'](self.sku, len(units), {'goods': goods, 'storage': 0, 'forum_fees': 0, 'units': units},
                                    self.item[2], now)

    def test_c_unit_is_priced_under_b(self):
        import time
        now = time.time()
        b, src = self.ceiling([self.unit(0.7, now)], now)
        c, _ = self.ceiling([self.unit(0.3, now)], now)
        self.assertEqual(src, 'price_ceiling + profit')
        self.assertLess(c, b)
        sells = self.g['expected_sells'](self.sku, [self.unit(0.7, now), self.unit(0.3, now)], now, self.item[3], self.item[5])
        self.assertEqual(sells[0], self.item[5])                         # B: the market median as before
        self.assertAlmostEqual(sells[1], self.item[5] * self.g['C_RATIO'])  # C, no C sales of ours: 0.73 of it

    def test_b_unit_turning_c_before_it_sells_is_priced_as_c(self):
        import time
        now = time.time()
        cut = 0.45 * self.item[3] * self.H
        lag = self.g['SALE_HOURS']['B'] * self.H
        early = {'expires_at': now + cut + lag / 2, 'grade': 'B'}        # B now, C before our median B sale time
        safe = {'expires_at': now + cut + lag * 2, 'grade': 'B'}
        sells = self.g['expected_sells'](self.sku, [early, safe], now, self.item[3], self.item[5])
        self.assertAlmostEqual(sells[0], self.item[5] * self.g['C_RATIO'])
        self.assertEqual(sells[1], self.item[5])

    def test_our_own_grade_sales_set_the_price_old_ones_never_above_the_market(self):
        import json, time
        now = time.time()
        med = self.item[5]
        with open(self.sales, 'w', encoding='utf-8') as f:
            for p in (med * 0.4, med * 0.5, med * 0.6):                  # our C sold at about half the median
                f.write(json.dumps({'ts': now - 3 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': int(p)}) + '\n')
            for p in (med * 2, med * 2, med * 2):                        # our A sold dear 2 days ago: the median stays the top
                f.write(json.dumps({'ts': now - 48 * self.H, 'sku': self.sku, 'grade': 'A', 'amount': int(p)}) + '\n')
        sells = self.g['expected_sells'](self.sku, [self.unit(0.3, now), self.unit(0.95, now)], now, self.item[3], med)
        self.assertEqual(sells[0], int(med * 0.5))
        self.assertEqual(sells[1], med)

    def test_recent_sales_set_the_price_above_the_market_latest_first(self):
        """pending-1240 (12/02 실큰두부): B sold 3,156-3,349 in the morning, then 3,550 x 8 from 08:32; the expected B price
        was the 24 h median 3,449.5 under the market's 3,538 and 16 quotes 10:05-12:42 were refused (2 passed). The last 5 of the day count,
        above the market median too; an A unit with too few A sales is never under that B price."""
        import json, time
        now = time.time()
        med = self.item[5]
        hi = int(med * 1.05)                             # 3,550 against 3,538 (G5c96ee78): inside RECENT_CAP
        rows = [(9 - i, int(med * 0.85)) for i in range(6)] + [(3 - i * 0.2, hi) for i in range(8)]
        with open(self.sales, 'w', encoding='utf-8') as f:
            for i, (h, a) in enumerate(rows):
                f.write(json.dumps({'ts': now - h * self.H, 'sku': self.sku, 'grade': 'B', 'amount': a, 'unit': 'b%d' % i}) + '\n')
            f.write(json.dumps({'ts': now - 1 * self.H, 'sku': self.sku, 'grade': 'A', 'amount': int(med * 1.5), 'unit': 'a1'}) + '\n')
        b = {'expires_at': now + self.item[3] * 0.7 * self.H, 'grade': 'B'}
        a = self.unit(0.95, now)
        sells = self.g['expected_sells'](self.sku, [b, a], now, self.item[3], med)
        self.assertEqual(sells, [hi, hi])                # B: the last 5 (all hi), above the median; A (1 sale): not under B
        hi_ceiling, _ = self.ceiling([b], now)
        open(self.sales, 'w').close()
        base_ceiling, _ = self.ceiling([b], now)
        self.assertGreater(hi_ceiling, base_ceiling)    # the ceiling follows; the profit line itself is the same code

    def test_recent_price_is_capped_and_a_follows_b_only_up(self):
        """review r1 I1: only units that sold count and our price follows our cost, so a recent price above RECENT_CAP x
        the market median is held there; review r1 M5: an A unit whose own recent price is under the recent B price gets
        the B price, a whole-round B gives A nothing, and the profit line is the #14522 one."""
        import json, time
        now = time.time()
        med = self.item[5]
        b = {'expires_at': now + self.item[3] * 0.7 * self.H, 'grade': 'B'}
        a = self.unit(0.95, now)
        with open(self.sales, 'w', encoding='utf-8') as f:
            for i in range(3):
                f.write(json.dumps({'ts': now - self.H, 'sku': self.sku, 'grade': 'B', 'amount': med * 3, 'unit': 'b%d' % i}) + '\n')
                f.write(json.dumps({'ts': now - self.H, 'sku': self.sku, 'grade': 'A', 'amount': int(med * 0.9), 'unit': 'a%d' % i}) + '\n')
            for i in range(5):                          # review r2 M2: future rows (a replay clock) would be the last 5
                f.write(json.dumps({'ts': now + (5 + i) * self.H, 'sku': self.sku, 'grade': 'B', 'amount': 1,
                                    'unit': 'future%d' % i}) + '\n')
        cap = med * self.g['RECENT_CAP']
        self.assertEqual(self.g['expected_sells'](self.sku, [b, a], now, self.item[3], med), [cap, cap])
        with open(self.sales, 'w', encoding='utf-8') as f:
            for i in range(3):
                f.write(json.dumps({'ts': now - 50 * self.H, 'sku': self.sku, 'grade': 'B', 'amount': int(med * 1.05), 'unit': 'o%d' % i}) + '\n')
                f.write(json.dumps({'ts': now - self.H, 'sku': self.sku, 'grade': 'A', 'amount': int(med * 0.9), 'unit': 'a%d' % i}) + '\n')
        self.assertEqual(self.g['expected_sells'](self.sku, [b, a], now, self.item[3], med), [med, int(med * 0.9)])
        self.assertEqual((self.g['PROFIT_MIN'], self.g['PROFIT_RATE']), (300, 0.10))
        self.assertEqual(self.g['with_profit'](3300), min(3000, 3300 / 1.1))

    def test_two_recent_sales_are_not_enough(self):
        import json, time
        now = time.time()
        med = self.item[5]
        with open(self.sales, 'w', encoding='utf-8') as f:
            for i in range(2):
                f.write(json.dumps({'ts': now - self.H, 'sku': self.sku, 'grade': 'B', 'amount': med * 3, 'unit': 'n%d' % i}) + '\n')
        b = {'expires_at': now + self.item[3] * 0.7 * self.H, 'grade': 'B'}
        self.assertEqual(self.g['expected_sells'](self.sku, [b, self.unit(0.95, now)], now, self.item[3], med), [med, med])

    def test_whole_round_when_the_last_day_is_thin_and_rows_are_checked(self):
        import json, time
        now = time.time()
        med = self.item[5]
        rows = [{'ts': now - 3 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': int(med * 0.9), 'unit': 'r1'},
                {'ts': now - 3 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': int(med * 0.9), 'unit': 'r2'}]
        rows += [{'ts': now - 40 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': int(med * p), 'unit': 'o%d' % i}
                 for i, p in enumerate((0.2, 0.3, 0.4))]
        rows += [{'ts': now - 40 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': True, 'unit': 'bad'},
                 {'ts': True, 'sku': self.sku, 'grade': 'C', 'amount': int(med * 0.05), 'unit': 'bad-ts'},
                 {'ts': now - 40 * self.H, 'sku': self.sku, 'grade': 'C', 'amount': int(med * 0.1), 'unit': 'o2'}]  # o2 corrected
        with open(self.sales, 'w', encoding='utf-8') as f:
            f.write('not json ' + self.sku + '\n["' + self.sku + '"]\n')
            for r in rows:
                f.write(json.dumps(r) + '\n')
        sells = self.g['expected_sells'](self.sku, [self.unit(0.3, now)], now, self.item[3], med)
        self.assertEqual(sells[0], int(med * 0.3))       # 2 in 24 h: the round's 5 units 0.2, 0.3, 0.1 (o2 later row), 0.9, 0.9

    def test_units_the_quote_does_not_describe_sell_at_the_median(self):
        import time
        now = time.time()
        sells = self.g['lot_sells'](self.sku, 3, {'units': [self.unit(0.3, now)]}, now, self.item[3], self.item[5])
        self.assertEqual(sells[1:], [self.item[5], self.item[5]])
        self.assertLess(sells[0], self.item[5])

    def test_unreadable_sales_file_falls_back_to_the_ratio(self):
        import time
        now = time.time()
        self.g['SALES_PATH'] = str(HERE / 'no-such-sales.jsonl')
        sells = self.g['expected_sells'](self.sku, [self.unit(0.3, now)], now, self.item[3], self.item[5])
        self.assertAlmostEqual(sells[0], self.item[5] * self.g['C_RATIO'])

    def test_list_rule_takes_the_grade_too(self):
        import time
        now = time.time()
        q = {'goods': 1, 'storage': 0, 'forum_fees': 0}
        b, src = self.g['break_even']('not-a-sku', 1, dict(q, units=[{'expires_at': now + 40 * self.H, 'grade': 'B'}]), 12000, now)
        c, _ = self.g['break_even']('not-a-sku', 1, dict(q, units=[{'expires_at': now + 40 * self.H, 'grade': 'C'}]), 12000, now)
        self.assertTrue(src.startswith('list'))
        even_c = 12000 * 0.6 * self.g['C_RATIO'] * 0.99 - 210 - 206
        self.assertAlmostEqual(c, self.g['with_profit'](even_c))
        self.assertLess(c, b)


class NonFoodBuy(unittest.TestCase):
    """대표님 12/01 #759 (decision #756): the food-only rule is lifted for well-selling non-food. Same checks as food:
    price_ceiling break-even (storage 0.5%/h, grade fall, warranty refund), at most 4, balance; no new gate."""

    def setUp(self):
        import os
        from runpy import run_path
        self.cwd = os.getcwd()
        os.chdir(HERE.parent)
        self.g = run_path(str(HERE / 'tools_src/buy_food_lot/logic.py'))['break_even'].__globals__
        self.pc = run_path(str(HERE / 'price_ceiling.py'))
        self.sku, self.item = max(((s, v) for s, v in self.pc['DATA']['items'].items()
                                   if v[1] == 'goods' and v[5] and v[7] >= 10), key=lambda sv: (sv[1][7], sv[0]))

    def tearDown(self):
        import os
        os.chdir(self.cwd)

    def be(self, goods, grade='A', storage=0, qty=1):
        import time
        q = {'goods': goods, 'storage': storage, 'forum_fees': 0,
             'units': [{'unit': 'u-%d' % i, 'grade': grade} for i in range(qty)]}
        return self.g['break_even'](self.sku, qty, q, self.item[2], time.time(), kind='goods')

    def test_goods_get_a_price_ceiling_not_an_error(self):
        ceiling, source = self.be(1)
        self.assertEqual(source, 'price_ceiling + profit (goods, hold %d h)' % self.g['GOODS_HOLD'])
        self.assertGreater(ceiling, 0)

    def test_goods_ceiling_counts_storage_and_warranty(self):
        """Under what food math gives at the same sale price: 0.5%/h storage over the hold and the grade's
        broken-unit refund (A 3%, net basis) come off."""
        ceiling, _ = self.be(1)
        sell = int(self.item[5])
        self.assertLess(ceiling, self.g['with_profit'](sell * 0.99 - 210 - 206))
        carrying = 1 + 0.005 * self.g['GOODS_HOLD']
        fee = sell // 100 + 210
        refund = 0.03 * (sell - fee + 206)
        expect = self.g['with_profit'](((sell - fee - refund) - 206) / carrying)
        self.assertAlmostEqual(ceiling, expect, delta=2)

    def test_b_goods_ceiling_under_a(self):
        a, _ = self.be(1, 'A')
        b, _ = self.be(1, 'B')
        self.assertLess(b, a)

    def test_quote_storage_lowers_the_ceiling(self):
        a, _ = self.be(1)
        s_small, _ = self.be(1, storage=2000)   # 12/07: normal sunk storage <= SUNK_DUES_CAP separated from single-lot ceiling
        self.assertEqual(s_small, a)
        s_big, _ = self.be(1, storage=6000)     # > SUNK_DUES_CAP still lowers ceiling to prevent cash cliff
        self.assertLess(s_big, a)

    def test_goods_not_in_price_data_use_list_with_storage(self):
        import time
        q = {'goods': 1, 'storage': 0, 'forum_fees': 0, 'units': [{'unit': 'u-1', 'grade': 'A'}]}
        c, src = self.g['break_even']('not-a-sku', 1, q, 20000, time.time(), kind='goods')
        self.assertTrue(src.startswith('list'))
        food, _ = self.g['break_even']('not-a-sku', 1, q, 20000, time.time())
        self.assertLess(c, food)

    def test_goal_lets_non_food_in_with_evidence(self):
        g = goal()
        self.assertNotIn('후보는 식품뿐', g)
        self.assertNotIn('비식품은 주문으로 확인된 것만 1개씩 사고', g)
        for s in ('잘 팔리는 비식품', "best_sellers {kind: 'goods'}", '고가 비식품은 1개씩'):
            self.assertIn(s, g)

    def test_description_says_food_or_goods(self):
        from runpy import run_path
        d = run_path(str(HERE / 'install_tools.py'))['TOOLS']['buy_food_lot'][0]
        self.assertNotIn('식품만', d)
        self.assertIn('비식품', d)

    def test_food_candidates_permission_timeout_is_45s(self):
        import install_tools
        self.assertEqual(install_tools.TOOLS['food_candidates'][1]['timeout'], 45)
        self.assertEqual(install_tools.move('food_candidates')['permission']['timeout'], 45)

    def test_goods_fast_skus_synced_with_food_candidates_fast_lane(self):
        import time
        from runpy import run_path
        fc_g = run_path(str(HERE / 'tools_src/food_candidates/logic.py'))
        self.assertEqual(self.g['GOODS_FAST_SKUS'], ('Ge7c7a1f6', 'G2d703bf8'))
        self.assertEqual(tuple(s for s, _ in fc_g['GOODS_FAST_LANE']), self.g['GOODS_FAST_SKUS'])
        now = time.time()
        self.assertTrue(self.g['_goods_is_fast']('Ge7c7a1f6', now))
        self.assertTrue(self.g['_goods_is_fast']('G2d703bf8', now))


if __name__ == '__main__':
    unittest.main()
