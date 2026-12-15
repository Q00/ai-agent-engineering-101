"""Fix v2 of the 12/02 merge (review-merge-1202 I1, I2, M1, M2), offline.
Run: python3 -I ops/test_fix_v2_1202.py  (from the round-4 folder)

I1  a regular's repurchase notice, the forum thanks line and the A2A contact push say only facts: the item is in
    stock now (count), the regular price while stock lasts. Never '챙겨/잡아/빼/남겨 두었다' (nothing is held).
I2  below-cost age cash-out is opt-in: only with logs/agecash-below.on; no file or a file check that fails = off; a
    quote row is below cost only when its 'below' is True; an old below-cost row goes back to break-even next requote.
M1  '두부로 할게요. 계란은 안 살게요' (a yes to another item in the same message) is not a no.
M2  the op declined re-offer note does not say to issue the checkout right away."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forum_menu as fm  # noqa: E402
import test_rankmax_1202 as tr  # noqa: E402
import test_restock_shoutout as trs  # noqa: E402
import contact_book as cb  # noqa: E402
import checkout_delivery as cd  # noqa: E402

HELD = re.compile(r'챙겨|잡아\s*(?:두|뒀|놨|놓)|빼\s*(?:두|뒀|놨|놓)|남겨\s*(?:두|뒀|놨|놓)|따로\s*(?:두|뒀)')
NOW, H, RICE = tr.NOW, tr.H, tr.RICE


class AgeBelowOptIn(unittest.TestCase):
    def test_no_file_is_off_on_file_is_on(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'logs').mkdir()
            self.assertFalse(fm.age_state(Path(d), [], NOW)['below'])               # nothing: break-even
            (Path(d) / 'logs' / 'agecash-below.off').write_text('')
            self.assertFalse(fm.age_state(Path(d), [], NOW)['below'])               # the old off file means nothing now
            (Path(d) / 'logs' / 'agecash-below.on').write_text('')
            self.assertTrue(fm.age_state(Path(d), [], NOW)['below'])                # 대표님 opt-in

    def test_a_file_check_that_fails_is_off(self):
        real = fm.Path.exists

        def boom(self, *a, **k):
            if self.name.startswith('agecash'):
                raise PermissionError(13, 'denied')
            return real(self, *a, **k)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'logs' / 'agecash-below.on').write_text('')
            fm.Path.exists = boom
            try:
                st = fm.age_state(Path(d), [], NOW)
            finally:
                fm.Path.exists = real
        self.assertFalse(st['below'])
        self.assertFalse(st['on'])                                                    # can't read the switches: no age cash-out

    def test_quote_row_without_below_true_is_break_even(self):
        ns = trs.load()['_checkout']() if False else None                            # noqa (kept simple below)
        q_ns = tr.QB
        old = tr.unit('u1', RICE, '쌀', 'A', 10000, 170)
        ev = tr.ceil99(10000 + 415)
        for row in ({'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500},                    # no 'below' key
                    {'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500, 'below': None},
                    {'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500, 'below': 1},
                    {'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500, 'below': 'yes'}):
            self.assertEqual(q_ns['unit_cash']({f'{RICE}|A': row}, old, NOW), ev, row)
        self.assertEqual(q_ns['unit_cash']({f'{RICE}|A': {'price': 6500, 'ts': NOW, 'by': 'agecash', 'floor': 6500,
                                                          'below': True}}, old, NOW), tr.ceil99(0.6 * 10000 + 415))

    def test_every_quote_block_copy_reads_below_is_true(self):
        root = HERE.parent
        files = [root / 'tools' / t / 'logic.py' for t in ('private_checkout', 'write_shop_card', 'refresh_full_card',
                                                          'check_item_inventory', 'restock_shoutout')]
        files += [HERE / 'tools_src' / t / 'logic.py' for t in ('private_checkout', 'write_shop_card', 'refresh_full_card',
                                                                'check_item_inventory')]
        files += [HERE / 'restock_shoutout' / 'logic.py']
        for f in files:
            if not f.exists():
                continue
            s = f.read_text(encoding='utf-8')
            self.assertNotIn("get('below') is not False", s, f)
            self.assertIn("r.get('below') is True", s, f)

    def test_old_below_cost_quote_goes_back_to_break_even_when_off(self):
        u = tr.AgeLadder.RICE_U
        q = {f'{RICE}|B': {'price': 36561, 'ts': NOW - 10, 'by': 'agecash', 'floor': 36561, 'below': True}}
        p = fm.requote_plan(tr.QB, {'units': [u]}, q, tr.settles([]), NOW, True, None, age=tr.age(below=False))
        ev = tr.ceil99(59633 + 415)
        self.assertEqual(p[RICE]['B'], {'price': ev, 'floor': ev, 'by': 'agecash', 'below': False})
        self.assertGreater(ev, 59633)
        with tempfile.TemporaryDirectory() as d:                                       # end to end: no .on file
            (Path(d) / 'logs').mkdir()
            st = fm.age_state(Path(d), [], NOW)
            p = fm.requote_plan(tr.QB, {'units': [u]}, q, tr.settles([]), NOW, True, None, age=st)
            self.assertEqual(p[RICE]['B']['price'], ev)


class FactsOnly(unittest.TestCase):
    setUp, tearDown = trs.Live.setUp, trs.Live.tearDown
    call, at, book, shout, agree, quote = trs.Live.call, trs.Live.at, trs.Live.book, trs.Live.shout, trs.Live.agree, \
        trs.Live.quote

    def regular(self, name='가씨', sku='MILK', n=3):
        T = trs.T0
        return {name: {sku: [[T - (25 + 24 * i) * H, f'o-{name}-{i}'] for i in range(n)]}}

    def test_regular_notice_says_in_stock_now_not_kept(self):
        self.book(self.regular())
        self.m.inv = {'units': [trs.MILK, dict(trs.MILK, unit='u7')], 'restock': {'open': False}}
        self.quote('MILK', 'A', 26000)
        self.call(op='due')
        n = self.call(op='notice', customer='가씨')['notice']
        self.assertIsNone(HELD.search(n), n)
        self.assertNotIn('떨어질 때쯤', n)
        self.assertIn('지난번에 사 가신', n)
        self.assertIn('지금 2개 있어요', n)
        self.assertIn('단골가 A등급 24,700크레딧이에요(재고가 있는 동안)', n)
        self.assertIn("이런 안내를 그만 받으시려면 '그만'이라고 말씀해 주세요", n)

    def test_regular_notice_without_offer_is_facts_only(self):
        self.book(self.regular())
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': False}}
        self.call(op='due')
        n = self.call(op='notice', customer='가씨')['notice']
        if n:                                                                        # no quote: no offer line
            self.assertIsNone(HELD.search(n), n)
            self.assertIn('지금 1개 있어요', n)

    def test_forum_thanks_line_facts_only(self):
        self.book({'가씨': {'MILK': [[trs.T0 - 30 * 3600, 'a']]}})
        self.agree('가씨')
        self.m.inv = {'units': [], 'restock': {'open': True, 'opens_at': trs.T0}}
        self.call(op='due')
        self.m.inv = {'units': [trs.MILK], 'restock': {'open': True, 'opens_at': trs.T0}}
        self.quote('MILK', 'A', 26000)
        self.call(op='restocked', sku='MILK')
        a = self.call(op='announce')
        self.assertIn('@가씨님', a['text'])
        self.assertIsNone(HELD.search(a['text']), a['text'])

    def test_contact_push_facts_only(self):
        n = {'ts': trs.T0, 'sku': 'RICE', 'event': 'rep:RICE:1', 'name': '쌀 5kg', 'why': 'repurchase',
             'offer': {'unit': 'u1', 'grade': 'B', 'price': 15000}}
        cards = [('박진호-0753', 'https://x.example/card')]
        p = cb.push_plan(cards, {'customers': {'박진호-0753': {'consent': {'ts': trs.T0}, 'notices': [n]}}},
                         {'sent': {}}, trs.T0, {'u1'})
        self.assertEqual(len(p), 1, p)
        t = p[0][3]
        self.assertIsNone(HELD.search(t), t)
        self.assertIn('지난번에 사 가신 쌀 5kg 지금 있어요', t)
        self.assertIn('단골가 B등급 15,000크레딧이에요(재고가 있는 동안)', t)

    def test_no_held_wording_left_in_live_code(self):
        root = HERE.parent
        for f in (HERE / 'restock_shoutout' / 'logic.py', root / 'tools' / 'restock_shoutout' / 'logic.py',
                  HERE / 'contact_book.py', root / 'notes.md', root / 'agent.json'):
            if f.exists():
                for i, ln in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
                    self.assertIsNone(HELD.search(ln), f'{f.name}:{i}: {ln.strip()[:120]}')


class DeclinedReoffer(unittest.TestCase):                    # M2
    def test_reoffer_note_waits_for_the_customer(self):
        src = (HERE / 'restock_shoutout' / 'logic.py').read_text(encoding='utf-8')
        i = src.index("'note': ('한 번만 다시 권한다")
        note = src[i:i + 700]
        self.assertNotIn('결제서를 바로 낸다', note)
        self.assertIn('분명히', note)
        self.assertIn('손님이 원하면', note)


class PartialYes(unittest.TestCase):                          # M1
    def test_yes_to_another_item_is_not_a_no(self):
        for t in ('두부로 할게요. 계란은 안 살게요', '그 두부 하나만 담아 줘요. 나머지는 사지 않을게요',
                  '네, 그 두부로요! 김치는 안 살게요', '그럼 쌀은 다음에 살게요. 이번엔 실큰두부로 할게요',
                  '계란은 안 살게요. 두부 한 팩만 살게요'):
            self.assertFalse(cd.declined_now(t), t)

    def test_real_nos_stay_nos(self):
        for t in ('아닙니다, 실큰두부는 찾던 보통 찌개용 두부와 달라서 안 사겠습니다. 오늘은 여기까지 할게요.',
                  '보통 두부가 없으니 그 실큰두부는 사지 않겠습니다. 오늘은 여기까지 할게요.',
                  '아니요, 연두부는 찾던 보통 두부와 달라서 사지 않겠습니다. 오늘 보통 두부가 없으면 이만 갈게요.',
                  '좋은 점은 구이용 삼겹살이 없다고 분명히 말씀해 주시고, 대체품 등급과 기한도 숨김없이 알려주신 거예요. '
                  '아쉬운 점은 오늘 제가 찾던 구이용 재고가 없었던 거고요. 오늘은 구매하지 않고 갈게요.',
                  '아뇨, 18개 묶음은 혼자 먹기엔 많고 C등급에 가격도 부담돼서 괜찮습니다. 오늘은 여기서 안 살게요.',
                  '확인 고맙습니다. 요거트는 이번엔 보류할게요. 우유도 안 살게요.',
                  '그럼 다음으로 할게요. 오늘은 안 살게요.', '안 살게요'):
            self.assertTrue(cd.declined_now(t), t)

    def test_stop_and_browse_words_are_not_yes(self):     # review-merge-v2 M1-a
        for t in ('안 살게요. 여기서 그만할게요', '오늘은 안 살게요. 이만할게요', '구경만 할게요. 안 살게요',
                  '안 사겠습니다. 다음 기회로 할게요', '오늘은 안 살게요, 그만 할게요'):
            self.assertTrue(cd.declined_now(t), t)
        for t in ('두부만 담아 주세요. 계란은 안 살게요', '두부 한 팩만 살게요. 계란은 안 살게요'):
            self.assertFalse(cd.declined_now(t), t)


if __name__ == '__main__':
    unittest.main()
