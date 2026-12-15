"""Rank-max levers 1-3 (12/02 22:10, 대표님 #15074 "개선안 적용해서 해", pending-improvements-1202-rankmax.md), offline.
Run: python3 -I ops/test_rankmax_1202.py  (from the round-4 folder)

1. age cash-out (agecash): a food unit held over AGE_H (72 h) of a SKU we sold none of in 48 h is quoted down a ladder
   (72-120 h break-even, 120-168 h 0.8 x cost, 168 h+ 0.6 x cost; only logs/agecash-below.on goes under cost,
   logs/agecash.off turns it all off). Water never. The lower of it and the old cash-out.
2. near-expiry exposure: the agent issues the clearance checkout in the same reply when the customer named the item and
   only units under 12 h fit (not when they asked for a long date); the menu may show a second low line when a unit
   has 6 h or less left (LOW_MAX 2, the second one only then).
3. regulars: op due takes a customer who bought the same SKU 2+ times even without consent (opt-outs never); their
   kept notice is said at their next message only (no forum name, no A2A push) and lapses after PREDICT_GRACE_H."""
import ast
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forum_menu as fm  # noqa: E402

LIVE = HERE.parent / 'tools' / 'restock_shoutout' / 'logic.py'
QB = fm.load_quote_block(LIVE if LIVE.exists() else HERE / 'restock_shoutout' / 'logic.py')
NOW = 1_800_000_000.0
H = 3600
RICE, WATER, MILK, TOFU, KIMCHI = 'Ge4110de8', 'G00b8acf0', 'G5b0a364e', 'Gd0204ca5', 'G02f9f99c'


def unit(u, sku, name, grade, cost, age_h, left_h=300.0, **kw):
    s = NOW - age_h * H
    return dict({'unit': u, 'sku': sku, 'name': name, 'grade': grade, 'cost': cost, 'kind': 'food',
                 'supplied_at': s, 'expires_at': NOW + left_h * H,
                 'cert': {'cert': {'unit': u, 'sku': sku, 'supplied_at': s, 'expires_at': NOW + left_h * H}}}, **kw)


def settles(rows):
    s = fm.Settles()
    s.add([{'seq': i + 1, 'ts': NOW - 60 * i, 'kind': 'settle', 'data': {'sku': k, 'grade': g, 'amount': a}}
           for i, (k, g, a) in enumerate(rows)], NOW)
    return s


def age(on=True, below=True, sold=()):
    return {'on': on, 'below': below, 'sold': set(sold)}


def ceil99(x):
    return math.ceil(x / 0.99)


class AgeLadder(unittest.TestCase):
    """(a)-(e) of lever 1."""
    RICE_U = unit('u-2c043fe20fce', RICE, '[안동농협] 26년 햅쌀 밥이 다르다 백진주쌀 20kg', 'B', 59633, 189)

    def plan(self, units, quotes=None, rows=(), core=None, **kw):
        return fm.requote_plan(QB, {'units': units}, quotes or {}, settles(rows), NOW, True, core, age=age(**kw))

    def test_a_rice_189h_no_median(self):
        p = self.plan([self.RICE_U])
        want = ceil99(0.6 * 59633 + 415)
        self.assertEqual(want, 36561)
        self.assertEqual(p[RICE]['B'], {'price': 36561, 'floor': 36561, 'by': 'agecash', 'below': True})
        p = self.plan([self.RICE_U], below=False)          # no logs/agecash-below.on: break-even
        ev = ceil99(59633 + 415)
        self.assertEqual(p[RICE]['B'], {'price': ev, 'floor': ev, 'by': 'agecash', 'below': False})

    def test_a_core_list_price_does_not_hide_it(self):     # 쌀 is a 주력품 kind: agecash comes first
        p = self.plan([self.RICE_U], core={RICE: 90000})
        self.assertEqual(p[RICE]['B']['by'], 'agecash')

    def test_ladder_steps(self):
        c = 10000
        for h, want in ((73, ceil99(c + 415)), (121, ceil99(0.8 * c + 415)), (169, ceil99(0.6 * c + 415))):
            p = self.plan([unit('u1', MILK, '서울우유 멸균우유 200mlx24개', 'B', c, h)])
            self.assertEqual(p[MILK]['B']['price'], want, h)
            p = self.plan([unit('u1', MILK, '서울우유 멸균우유 200mlx24개', 'B', c, h)], below=False)
            self.assertEqual(p[MILK]['B']['price'], ceil99(c + 415), h)

    def test_b_60h_unchanged(self):
        p = self.plan([unit('u1', RICE, '백진주쌀 20kg', 'B', 59633, 60)])
        self.assertFalse(any(isinstance(v, dict) and v.get('by') == 'agecash' for v in (p.get(RICE) or {}).values()), p)

    def test_c_sold_in_48h_unchanged(self):
        p = self.plan([self.RICE_U], sold={RICE})
        self.assertNotIn(RICE, p)

    def test_d_water_unchanged(self):
        p = self.plan([unit('u1', WATER, '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', 'C', 1394, 186),
                       unit('u2', 'Gd67704cc', '조이워터 생수 500ml 20병', 'C', 1742, 132)])
        self.assertEqual(p, {})

    def test_goods_unchanged(self):                        # goods floor (nonfood3) is never lowered
        p = self.plan([unit('u1', 'Ge7c7a1f6', '크리넥스 3겹 데코&소프트', 'A', 14999, 100, kind='goods', expires_at=None)])
        self.assertFalse(any(isinstance(v, dict) and v.get('by') == 'agecash' for v in (p.get('Ge7c7a1f6') or {}).values()))

    def test_high_ticket_goods_age_pricing(self):          # 12/07 cand3: flat goodscash liquidation after 24h stops sunk-storage escalation
        u4 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 4, kind='goods', expires_at=None), list_price=649000)
        p4 = self.plan([u4])
        self.assertEqual(p4['G4e4eabdb']['A'], 480200)
        u14 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 14, kind='goods', expires_at=None), list_price=649000)
        p14 = self.plan([u14])
        self.assertEqual(p14['G4e4eabdb']['A'], 467200)
        self.assertLess(p14['G4e4eabdb']['A'], p4['G4e4eabdb']['A'])
        # 24-36h: drops to flat 70% list (454,300) via goodscash with sunk-storage-free floor (430,849)
        u30 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 30, kind='goods', expires_at=None), list_price=649000)
        p30 = self.plan([u30])
        self.assertEqual(p30['G4e4eabdb']['A'], {'price': 454300, 'floor': 430849, 'by': 'goodscash'})
        # 36-40h: flat 68% list (441,300); with below=False stays 441,300; with below=True (agecash-below.on): 40h->63% (408,800), 44h->60% (389,400)
        u38 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 38, kind='goods', expires_at=None), list_price=649000)
        u42 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 42, kind='goods', expires_at=None), list_price=649000)
        u44 = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'A', 413405, 44, kind='goods', expires_at=None), list_price=649000)
        self.assertEqual(self.plan([u38])['G4e4eabdb']['A'], {'price': 441300, 'floor': 430849, 'by': 'goodscash'})
        self.assertEqual(self.plan([u44], below=False)['G4e4eabdb']['A'], {'price': 441300, 'floor': 430849, 'by': 'goodscash'})
        self.assertEqual(self.plan([u42])['G4e4eabdb']['A'], {'price': 408800, 'floor': 376035, 'by': 'goodscash', 'below': True})
        self.assertEqual(self.plan([u44])['G4e4eabdb']['A'], {'price': 389400, 'floor': 376035, 'by': 'goodscash', 'below': True})
        q44 = {'G4e4eabdb|A': {'price': 389400, 'ts': NOW - 60, 'by': 'goodscash', 'floor': 376035, 'below': True}}
        self.assertEqual(fm.requote_plan(QB, {'units': [u44]}, q44, settles([]), NOW, True, None, age=age()), {})
        rev = fm.requote_plan(QB, {'units': [u4]}, q44, settles([]), NOW, True, None, age=age())
        self.assertEqual(rev['G4e4eabdb']['A'], {'price': 480200, 'revoke': True})
        # Grade B after 48h with below=True drops smoothly to 55% (356,900, floor 334,277) -> 72h+ 45% (292,000, floor 271,640)
        u50b = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'B', 413405, 50, kind='goods', expires_at=None), list_price=649000)
        u75b = dict(unit('f1', 'G4e4eabdb', '[삼성무료설치] 일반형 냉장고 298L', 'B', 413405, 75, kind='goods', expires_at=None), list_price=649000)
        self.assertEqual(self.plan([u50b], below=False)['G4e4eabdb']['B'], {'price': 475420, 'floor': 475420, 'by': 'goodscash'})
        self.assertEqual(self.plan([u50b])['G4e4eabdb']['B'], {'price': 356900, 'floor': 334277, 'by': 'goodscash', 'below': True})
        self.assertLess(self.plan([u50b])['G4e4eabdb']['B']['price'], self.plan([u44])['G4e4eabdb']['A']['price'])
        self.assertEqual(self.plan([u75b])['G4e4eabdb']['B'], {'price': 292000, 'floor': 271640, 'by': 'goodscash', 'below': True})

    def test_low_ticket_goods_bleach_liquidation_after_24h(self):
        # 12/07 rank1: non-food goods with list_price < 80k (e.g. bleach G2d703bf8) also liquidate via goodscash >= 24h
        bl10 = dict(unit('b1', 'G2d703bf8', '유한젠 멀티액션 표백제 2kg', 'A', 11343, 10, kind='goods', expires_at=None), list_price=24150)
        self.assertEqual(self.plan([bl10]), {})
        bl25 = dict(unit('b1', 'G2d703bf8', '유한젠 멀티액션 표백제 2kg', 'A', 11343, 25, kind='goods', expires_at=None), list_price=24150)
        p25 = self.plan([bl25])
        self.assertEqual(p25['G2d703bf8']['A'], 16900)
        bl50b = dict(unit('b1', 'G2d703bf8', '유한젠 멀티액션 표백제 2kg', 'B', 11343, 50, kind='goods', expires_at=None), list_price=24150)
        p50b = self.plan([bl50b])
        self.assertEqual(p50b['G2d703bf8']['B'], {'price': 13280, 'floor': 9379, 'by': 'goodscash', 'below': True})
        bl75b = dict(unit('b1', 'G2d703bf8', '유한젠 멀티액션 표백제 2kg', 'B', 11343, 75, kind='goods', expires_at=None), list_price=24150)
        p75b = self.plan([bl75b])
        self.assertEqual(p75b['G2d703bf8']['B'], {'price': 10860, 'floor': 7660, 'by': 'goodscash', 'below': True})

    def test_e_lower_of_cashout_and_agecash(self):
        u = unit('u1', MILK, '서울우유 멸균우유 200mlx24개', 'C', 10000, 130, left_h=20)
        age_p = ceil99(0.8 * 10000 + 415)                  # 8,500
        p = self.plan([u], rows=[(MILK, 'C', 7000)] * 3)    # cash-out 7,000 x 0.90 = 6,300: lower
        self.assertEqual(p[MILK]['C']['price'], 6300)
        self.assertNotEqual(p[MILK]['C'].get('by'), 'agecash')
        p = self.plan([u], rows=[(MILK, 'C', 9800)] * 3)    # cash-out 8,820 > 8,500: agecash
        self.assertEqual((p[MILK]['C']['price'], p[MILK]['C']['by']), (age_p, 'agecash'))
        p = self.plan([u], rows=[(MILK, 'C', 9800)] * 3, below=False)   # break-even 10,521 > 8,820: cash-out
        self.assertEqual(p[MILK]['C']['price'], 8820)

    def test_off_and_taken_back(self):
        q = {f'{RICE}|B': {'price': 36561, 'ts': NOW - 10, 'by': 'agecash', 'floor': 36561, 'below': True}}
        p = fm.requote_plan(QB, {'units': [self.RICE_U]}, q, settles([]), NOW, True, None, age=age(on=False))
        self.assertTrue(p[RICE]['B'].get('revoke'), p)
        p = fm.requote_plan(QB, {'units': [self.RICE_U]}, q, settles([]), NOW, True, None, age=age(sold={RICE}))
        self.assertTrue(p[RICE]['B'].get('revoke'), p)
        p = fm.requote_plan(QB, {'units': [self.RICE_U]}, q, settles([]), NOW, True, None, age=age())
        self.assertNotIn(RICE, p)                           # already this quote: nothing to write
        p = fm.requote_plan(QB, {'units': [self.RICE_U]}, {}, settles([]), NOW, True, None)
        self.assertEqual(p, {})                             # no age state given: the old rule alone

    def test_apply_shown_and_unit_floor(self):
        young = unit('u-young', RICE, '[안동농협] 26년 햅쌀 밥이 다르다 백진주쌀 20kg', 'B', 59633, 10)
        inv = {'units': [self.RICE_U, young]}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'quotes.json'
            path.write_text('{}', encoding='utf-8')
            plan = fm.requote_plan(QB, inv, {}, settles([]), NOW, True, None, age=age())
            out = fm.apply_plan(QB, path, inv, plan, NOW)
            self.assertEqual(out, {RICE: {'B': 36561}})
            q = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(q[f'{RICE}|B'], {'price': 36561, 'ts': NOW, 'by': 'agecash', 'floor': 36561, 'below': True})
            st = QB['stock'](inv, RICE, NOW)
            self.assertEqual(QB['quote_prices'](q, RICE, st['floors'], NOW)['B'], 36561)
            self.assertEqual(QB['unit_cash'](q, self.RICE_U, NOW), 36561)
            self.assertIsNone(QB['unit_cash'](q, young, NOW))   # a 10 h unit keeps its own floor
            text, chosen = fm.build_text(QB, inv, q, settles([]), NOW, 0)
            self.assertIn('B36,561', text)


class QuoteBlock(unittest.TestCase):
    """The shared quote block, as every tool has it (ops/test_quote_block.py checks they are one text)."""

    def setUp(self):
        src = (HERE / 'tools_src' / 'private_checkout' / 'logic.py').read_text(encoding='utf-8')
        a, b = src.index('# --- shared quote block'), src.index('# --- end shared quote block')
        self.ns = {'json': json, 'os': os}
        exec(src[a:b], self.ns)

    def test_agecash_any_grade_cashout_still_c_only(self):
        ns = self.ns
        old = unit('u1', RICE, '쌀', 'A', 10000, 170)
        q = {f'{RICE}|A': {'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500, 'below': True},
             f'{MILK}|B': {'price': 5000, 'ts': NOW, 'by': 'cashout', 'floor': 5000}}
        self.assertEqual(ns['quote_floor'](q, RICE, 'A', NOW), 6500)
        self.assertIsNone(ns['quote_floor'](q, MILK, 'B', NOW))            # cash-out stays grade C only
        self.assertEqual(ns['unit_cash'](q, old, NOW), ceil99(0.6 * 10000 + 415))
        self.assertEqual(ns['unit_cash'](q, dict(old, supplied_at=NOW - 130 * H, cert={}), NOW), ceil99(0.8 * 10000 + 415))
        q[f'{RICE}|A']['below'] = False                                      # below.on missing when it was written
        self.assertEqual(ns['unit_cash'](q, old, NOW), ceil99(10000 + 415))
        self.assertIsNone(ns['unit_cash'](q, dict(old, supplied_at=NOW - 20 * H, cert={}), NOW))
        self.assertIsNone(ns['unit_cash'](q, dict(old, name='생수 2L'), NOW))
        self.assertIsNone(ns['unit_cash']({}, old, NOW))
        self.assertGreaterEqual(ns['age_floor'](dict(old, cost=0), NOW, True), ns['CASHOUT_MIN'])   # never under 420


class AgeState(unittest.TestCase):
    def test_files_and_our_sales(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'logs').mkdir()
            rows = [{'ts': NOW - 47 * H, 'sku': MILK}, {'ts': NOW - 49 * H, 'sku': RICE}, {'sku': TOFU}]
            st = fm.age_state(Path(d), rows, NOW)
            self.assertEqual(st, {'on': True, 'below': False, 'sold': {MILK}, 'c_last': {}})   # fix-v2 I2: below cost is opt-in
            (Path(d) / 'logs' / 'agecash-below.on').write_text('')
            self.assertTrue(fm.age_state(Path(d), rows, NOW)['below'])
            (Path(d) / 'logs' / 'agecash.off').write_text('')
            self.assertFalse(fm.age_state(Path(d), rows, NOW)['on'])


class NearExpiry(unittest.TestCase):
    """Lever 2."""

    def fmt(self):
        src = (HERE / 'agent_kit_records.py').read_text(encoding='utf-8')
        n = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.AugAssign)
                 and getattr(n.target, 'attr', None) == 'FORMAT')
        return ast.literal_eval(n.value)

    def test_a_named_item_only_short_units_issue_now(self):
        t = self.fmt()
        self.assertIn('When only a unit with under 12 hours left (hours_left < 12, clearance units too) fits the item the '
                      'customer asked for and they stated no date condition, create that unit\'s checkout in this same reply', t)
        self.assertIn('say the date and time it expires in that reply', t)
        self.assertNotIn('do not create its checkout first: say the item, grade, the date', t)

    def test_b_long_date_asked_holds_back(self):
        t = self.fmt()
        self.assertIn('If the customer asked for a long date (기한 넉넉한 것, 오래가는 것) and only such units fit, do not create it', t)

    def short_c(self, u, sku, name, left_h):              # a C unit on clearance: 48 h shelf, left_h left
        return dict(unit(u, sku, name, 'C', 2000, 48 - left_h, left_h=left_h))

    def test_c_two_low_lines_only_with_a_6h_unit(self):
        self.assertEqual(fm.LOW_MAX, 2)
        inv = {'units': [self.short_c('u1', TOFU, '[농협] 안동생명콩 국산콩 연두부 300g', 5),
                         self.short_c('u2', KIMCHI, '한상궁김치 총각김치 2kg', 4),
                         unit('u3', MILK, '서울우유 멸균우유 200mlx24개', 'B', 8826, 10, left_h=200)]}
        text, chosen = fm.build_text(QB, inv, {}, settles([]), NOW, 0)
        self.assertIn(TOFU, chosen)
        self.assertIn(KIMCHI, chosen)
        self.assertLessEqual(len(text), fm.VIEW)
        inv = {'units': [unit('u1', TOFU, '[농협] 안동생명콩 국산콩 연두부 300g', 'C', 2000, 18, left_h=24),
                         unit('u2', KIMCHI, '한상궁김치 총각김치 2kg', 'C', 2000, 18, left_h=24),
                         unit('u3', MILK, '서울우유 멸균우유 200mlx24개', 'B', 8826, 10, left_h=200)]}
        q = {f'{TOFU}|C': {'price': 3000, 'ts': NOW, 'by': 't'}, f'{KIMCHI}|C': {'price': 3000, 'ts': NOW, 'by': 't'},
             f'{MILK}|B': {'price': 12000, 'ts': NOW, 'by': 't'}}
        text, chosen = fm.build_text(QB, inv, q, settles([]), NOW, 0)
        self.assertEqual(len([s for s in chosen if s in (TOFU, KIMCHI)]), 1, text)   # 24 h only: one low line
        self.assertLessEqual(len(text), fm.VIEW)


# --- lever 3: the restock tool's own harness
import test_restock_shoutout as trs  # noqa: E402
import contact_book as cb  # noqa: E402


class Regulars(unittest.TestCase):
    setUp, tearDown = trs.Live.setUp, trs.Live.tearDown
    call, at, book, shout, agree, quote = trs.Live.call, trs.Live.at, trs.Live.book, trs.Live.shout, trs.Live.agree, \
        trs.Live.quote

    def regular(self, name='가씨', sku='MILK', n=3):      # bought every 24 h, the last 25 h ago: due 1 h ago
        T = trs.T0
        return {name: {sku: [[T - (25 + 24 * i) * H, f'o-{name}-{i}'] for i in range(n)]}}

    def test_a_regular_without_consent_is_due_kept_and_told_first(self):
        self.book(self.regular())
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        self.quote('MILK', 'A', 26000)
        d = self.call(op='due')
        self.assertEqual(d['kept_from_stock'], 1, d)
        n = self.call(op='notice', customer='가씨')
        self.assertIn('지난번에 사 가신', n['notice']); self.assertNotIn('챙겨', n['notice'])   # facts only (fix-v2 I1)
        self.assertIn('단골가 A등급 24,700크레딧', n['notice'])

    def test_b_opt_out_left_out(self):
        self.book(self.regular())
        self.call(op='opt_out', customer='가씨')
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        d = self.call(op='due')
        self.assertEqual((d['kept_from_stock'], d['buy']), (0, []))

    def test_c_one_buy_left_out(self):
        self.book(self.regular(n=1))
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        d = self.call(op='due')
        self.assertEqual((d['kept_from_stock'], d['buy']), (0, []))

    def test_d_no_a2a_push_without_consent(self):
        self.book(self.regular())
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        self.quote('MILK', 'A', 26000)
        self.call(op='due')
        s = self.shout()
        self.assertTrue(any(n.get('why') == 'repurchase' for n in s['customers']['가씨']['notices']))
        asks = [{'ts': trs.T0, 'customer': '가씨', 'kind': '지난', 'status': 'asked'}]    # today's survey already asked
        plan = cb.push_plan([('가씨', {'url': 'https://x'})], s, {'sent': {}}, trs.T0, units={'u1'}, survey=asks)
        self.assertEqual([p for p in plan if p[2] == 'repurchase'], [])

    def test_e_forum_names_no_new_regular(self):
        self.book(self.regular())
        self.m.inv = {'units': [], 'restock': {'open': True, 'opens_at': trs.T0}}
        d = self.call(op='due')
        self.assertEqual([(b['sku'], b['qty']) for b in d['buy']], [('MILK', 1)], d)
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': True, 'opens_at': trs.T0}}
        self.quote('MILK', 'A', 26000)
        r = self.call(op='restocked', sku='MILK')
        self.assertIn({'customer': '가씨', 'why': 'repurchase'}, r['picked'])
        a = self.call(op='announce')
        self.assertNotIn('가씨', a.get('text') or '')

    def test_kept_lapses_after_grace(self):
        self.book(self.regular())
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        self.quote('MILK', 'A', 26000)
        self.assertEqual(self.call(op='due')['kept_from_stock'], 1)
        self.at(trs.T0 + (self.ns['PREDICT_GRACE_H'] + 1) * H)
        self.call(op='stats')                                   # any op prunes
        s = self.shout()
        self.assertFalse([n for n in s['customers']['가씨']['notices'] if n.get('why') == 'repurchase'])
        self.assertEqual(self.ns['_promised'](s, 'MILK', self.clock[0]), 0)

    def test_consented_customer_kept_as_before(self):
        self.book(self.regular(n=1))
        self.agree('가씨')
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        self.quote('MILK', 'A', 26000)
        self.assertEqual(self.call(op='due')['kept_from_stock'], 1)
        self.at(trs.T0 + (self.ns['PREDICT_GRACE_H'] + 1) * H)
        self.call(op='stats')
        self.assertTrue([n for n in self.shout()['customers']['가씨']['notices'] if n.get('why') == 'repurchase'])


if __name__ == '__main__':
    unittest.main()
