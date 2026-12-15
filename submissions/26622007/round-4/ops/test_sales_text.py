"""Sales text (W-20261127-0950-AX판매개선, 대표님 #13645): what the kit tells the model about near-expiry units and
asked-for buys, read from the exact sources the kit loads (ak.FORMAT addition, notes.md operator lines).
Run from ops/: PYTHONPATH=<a temp dir with pytest> ~/ax-round4-venv/bin/python -m pytest -q test_sales_text.py"""
import ast
import sys
import json
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def kit_format():
    src = (HERE / 'agent_kit_records.py').read_text(encoding='utf-8')
    fmt = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.AugAssign)
               and getattr(n.target, 'attr', None) == 'FORMAT')
    return ast.literal_eval(fmt.value)


def operator_lines():
    return [x for x in (HERE.parent / 'notes.md').read_text(encoding='utf-8').splitlines() if x.startswith('[운영자')]


class NearExpiry(unittest.TestCase):
    def test_format_holds_checkout_under_12h(self):
        text = kit_format()
        self.assertIn('under 12 hours', text)
        self.assertNotIn('do not create its checkout first', text)            # rank-max 12/02: issue now
        self.assertIn("create that unit's checkout in this same reply", text)
        self.assertIn('they stated no date condition', text)
        self.assertIn('If the customer asked for a long date', text)
        self.assertIn('the date and time it expires', text)
        self.assertIn('when a unit with 12 hours or more left also fits, issue with that one as usual', text)   # I3
        self.assertIn('A clearance unit is created without price', text)                      # I4
        self.assertIn('unless a lower price down to clearance.floor was agreed: then pass that price', text)   # r2 I-1
        self.assertIn('unless the customer named the near-expiry or clearance unit', text)   # r2 M-1
        self.assertIn('Otherwise hold back only when', text)                                   # M1
        # checkout-first for everything else stays
        self.assertIn('create the checkout in this same reply at the shown price', text)

    def test_clearance_line_no_longer_issues_first(self):
        line = next(x for x in operator_lines() if '떨이]' in x)
        self.assertNotIn('첫 답에서 그 unit으로 private_checkout을 price 없이 바로 내서', line)
        self.assertIn('12시간 미만', line)
        self.assertIn('기한 조건(기한 넉넉한 것, 오래가는 것)을 말하지 않았으면 이번 답에서 그 unit으로 private_checkout을 price 없이 바로 내서', line)   # rank-max 12/02
        self.assertIn('만료 날짜와 시각·등급·가격을 같은 답에서 말한다', line)
        self.assertIn('기한 넉넉한 것을 원했으면 결제서를 먼저 내지 않고', line)
        self.assertIn('clearance.floor까지만', line)              # prices and floors unchanged
        self.assertIn('생수 가격은 그대로다', line)
        self.assertNotIn('이미 결제서를 달라고 했거나 그 unit을 짚어 물었으면 이번 답에서', line)
        self.assertIn('12시간 이상 남은 unit도 맞으면 그 unit으로 평소대로 낸다(손님이 떨이 unit을 짚었으면 그 unit)', line)
        self.assertIn('떨이 unit은 남은 시간과 상관없이 price 없이 내고, 흥정으로 clearance.floor 이상에서 합의한 값만', line)
        self.assertIn("앞의 '만료 임박 재고 우선 판매' 메모보다 이 지시가 먼저다", line)       # r2 I-2 (notes 33)

    def test_asked_buy_reads_all_options(self):
        line = next(x for x in operator_lines() if x.startswith('[운영자 최신 지시 11/26] 손님이 찾았는데'))
        self.assertIn('buy_options 1~3번째', line)
        self.assertIn('공급 창당 최대 3품목, 기존 hard_limits 유지', line)   # caps unchanged

    def test_one_line_each(self):                                           # review 1 M3: no duplicate came back
        lines = operator_lines()
        self.assertEqual(sum(x.startswith('[운영자 최신 지시 11/26] 손님이 찾았는데') for x in lines), 1)
        self.assertEqual(sum('떨이]' in x for x in lines), 1)

    def test_food_candidates_note_matches(self):                            # review 1 I1: the tool says the same
        src = (HERE / 'tools_src' / 'food_candidates' / 'logic.py').read_text(encoding='utf-8')
        self.assertNotIn('첫 번째 buy_options SKU', src)
        self.assertIn('buy_options 1~3번째에서 손님이 쓴 것과 같은 식품', src)
        self.assertIn('셋 다 다르면 건너뜀', src)


class Replies(unittest.TestCase):
    def test_format_reply_rules(self):
        text = kit_format()
        for s in ('say what you can do first', 'Never write null, 하한가, 하한, 떨이가, floor or clearance',
                  'nor 안내가 meaning a price', 'say it in one sentence and add what you can offer instead',
                  'never make up a fact', 'look the item up with {sku} before you give its expiry',
                  'offer the one closest unit you hold', "a date and time from the tool's until as written",
                  "say its result's price and until exactly as written", 'not cut to the hour',
                  'once a conversation and only when it is the same item', '계란 20구 is 20 eggs',
                  'not when they refused substitutes'):
            self.assertIn(s, text)

    def test_goal_greeting_only_same_item(self):
        import json
        g = json.loads((HERE.parent / 'agent.json').read_text(encoding='utf-8'))['goal']
        self.assertNotIn('첫마디에 반드시 지난 구매나 지난번 찾던 물건', g)
        self.assertIn('이번에 찾는 물건과 같은 품목일 때만', g)
        self.assertIn('가장 가까운 1개를 이름·등급·기한·가격으로 함께 권한다', g)

    def test_ask_contact_text(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('rs_logic', HERE / 'restock_shoutout' / 'logic.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertFalse(hasattr(m, 'ASK_CONTACT'))           # 12/01 #14815: no consent or contact question at all
        self.assertFalse(hasattr(m, 'CONSENT_Q'))
        self.assertNotIn('알려 드려도 될까요', (HERE / 'restock_shoutout' / 'logic.py').read_text(encoding='utf-8'))
        src = (HERE / 'restock_shoutout' / 'logic.py').read_text(encoding='utf-8')
        import re
        says = re.findall(r"(?:say=|'say': )f?'([^']*)'", src)
        self.assertGreaterEqual(len(says), 6)
        for say in says:                                     # review s3 I1/M7: no restock promise, one voice
            for s in ('들여놓', '입고 때', '연락드릴게요', '재고가 없어요'):
                self.assertNotIn(s, say)

    def test_tool_notes_carry_no_banned_words(self):          # review s3 I3: tool text the model reads each call
        src = (HERE / 'tools_src' / 'check_item_inventory' / 'logic.py').read_text(encoding='utf-8')
        import re
        notes = (re.findall(r"CLEAR_NOTE = \('(.*?)'\)", src, re.S) + re.findall(r"'note(?:_price)?': '([^']*)'", src)
                 + re.findall(r"(?:set_note = |\['quote_kept_note'\] = )'([^']*)'", src))
        self.assertGreaterEqual(len(notes), 5)
        for n in notes:
            for w in ('떨이가', '안내가', '하한가', 'null'):
                self.assertNotIn(w, n)


class Substitute(unittest.TestCase):
    """11/30 owner-1130 후보 2 (W-20261124-1650-AXRound4준비): two first replies issued a substitute the customer never
    chose. 66f68bdb 13:50 '1인분 소량 즉석조리식품 … 결제서 부탁' -> 실큰두부 300g B 2,903 issued first, refused, cancelled.
    25bdc803 13:17 '흰 우유 작은 포장 … 결제서도 주세요' (earlier '큰 묶음 말고 작은 포장') -> 190ml×18 C 20,450 issued
    first while the reply said '이 대체품을 원하시면 말씀해 주세요'; no answer, unpaid. Thoughts (react.jsonl): 66f68bdb
    '1인분 소량 조건에 맞습니다 … 결제서를 발급합니다', 25bdc803 '가장 가까운 대체품으로 결제서를 발급합니다' - the old
    'offer the one closest unit' line was read as issue it. Wording only: no issue block, no new guard (review r1 I1, M1)."""

    def test_substitute_is_asked_not_issued_first(self):
        text = kit_format()
        self.assertIn('do not create its checkout in this reply, even when the customer asked for a checkout', text)
        self.assertIn("'대체품 ○○(등급·가격·기한)은 어떠세요?'", text)
        self.assertIn('create it once the customer picks it', text)
        self.assertNotIn('offer the one closest unit you hold (same food first) with its name', text)   # the misread line

    def test_kind_named_is_not_any_catalog_member(self):                    # 66f68bdb: 즉석조리식품 -> 두부
        text = kit_format()
        self.assertIn('only a unit they would call that kind is the item, not one the catalog merely files there', text)

    def test_stated_pack_words_make_a_bundle_a_substitute(self):            # 25bdc803: 작은 포장 -> 190ml×18 (r1 I1)
        text = kit_format()
        self.assertIn('A size or pack they stated in words (작은 포장, 큰 묶음 말고, 1인분, 소량) is named too', text)
        self.assertIn('a bigger pack or a bundle of many (190ml×18) is then a substitute', text)
        self.assertNotIn('작은 우유', text)                                  # r1 I1: read as 190ml×18 fits

    def test_same_item_still_issued_at_once(self):                          # the checkout-first sale stays
        text = kit_format()
        self.assertIn('When a unit is the item and size they named (size only when they stated one), issue it at once', text)
        self.assertIn('create the checkout in this same reply at the shown price', text)
        self.assertIn('not when they refused substitutes', text)

    def test_runtime_does_not_send_the_question_back(self):    # regression pin (passes before too, r1 M2): no first_back
        import checkout_delivery as cd
        for reply in ('대체품 실큰두부 300g×1팩(B등급·2,903크레딧·12/01 03:20까지)은 어떠세요?',
                      '우유 200ml×24개는 지금 없어요. 대체품 흰 우유 190ml×18개(C등급·20,450크레딧·12/01 11:35까지)은 어떠세요?'):
            self.assertFalse(cd.offered_not_issued(reply, now=1796012297), reply)


class Until(unittest.TestCase):
    NOW = 1795740000.0                                   # 2026-11-27 09:40 KST

    def test_items_get_date(self):
        import agent_kit_records as rec
        out = {'ok': True, 'result': {'ok': True, 'sku': '쌀', 'count': 2, 'items': [
            {'unit': 'u-1', 'hours_left': 41.5}, {'unit': 'u-2', 'hours_left': 0.2}, {'unit': 'u-3'}]}}
        rec.with_until(out, self.NOW)
        r = out['result']
        self.assertEqual(r['now'], '11/27 09:40 KST')                # the minute it was read
        self.assertEqual(r['items'][0]['until'], '11/29 03시 KST')    # an older tool (no until): the hour, as before
        self.assertEqual(r['items'][1]['until'], '11/27 09시 KST')
        self.assertNotIn('until', r['items'][2])

    def test_tool_until_kept_to_the_minute(self):             # 11/27 0b2461b6: '18시까지' against a signed 18:27
        import agent_kit_records as rec
        out = {'ok': True, 'result': {'ok': True, 'sku': '두부', 'count': 3, 'items': [
            {'unit': 'u-1', 'hours_left': 7.4, 'until': '11/27 18:27 KST'},
            {'unit': 'u-2', 'hours_left': 2.0, 'until': 'soon'},          # not the tool's form: the hour from hours_left
            {'unit': 'u-3', 'until': None}]}}
        rec.with_until(out, 1795745219.0)                            # 11:06:59 KST, the 0b2461b6 look-up
        items = out['result']['items']
        self.assertEqual(items[0]['until'], '11/27 18:27 KST')
        self.assertNotIn('18시', json.dumps(items[0], ensure_ascii=False))
        self.assertEqual(items[1]['until'], '11/27 13시 KST')
        self.assertNotIn('until', items[2])
        self.assertEqual(out['result']['now'], '11/27 11:06 KST')

    @unittest.skipUnless(__import__('importlib.util').util.find_spec('httpx'), 'the tool imports httpx (market venv)')
    def test_tool_gives_until_from_expires_at(self):           # the forged tool's own until, the certificate's minute
        import importlib.util
        spec = importlib.util.spec_from_file_location('cii_logic', HERE / 'tools_src' / 'check_item_inventory' / 'logic.py')
        lg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lg)
        ea = 1795771679                                              # 11/27 18:27:59 KST
        self.assertEqual(lg.until({'expires_at': ea}), '11/27 18:27 KST')
        self.assertEqual(lg.until({'expires_at': float(ea)}), '11/27 18:27 KST')
        cert = {'unit': 'u-1', 'cert': {'unit': 'u-1', 'kind': 'food', 'grade': None, 'expires_at': ea}}
        self.assertEqual(lg.until({'unit': 'u-1', 'expires_at': ea + 3600, 'cert': cert}, ea - 3600), '11/27 18:27 KST')   # signed one first
        # review 2 N2: the signed expiry already past while the inventory date is not -> no until (not a past time)
        self.assertIsNone(lg.until({'unit': 'u-1', 'expires_at': ea + 3600, 'cert': cert}, ea))
        self.assertIsNone(lg.until({'unit': 'u-1', 'expires_at': ea + 3600, 'cert': cert}, ea + 60))
        other = {'cert': {'unit': 'u-9', 'expires_at': ea}}
        self.assertEqual(lg.until({'unit': 'u-1', 'expires_at': ea + 3600, 'cert': other}, ea + 60), '11/27 19:27 KST')  # not this unit's
        for u in ({}, {'expires_at': 0}, {'expires_at': True}, {'expires_at': '1795771679'}):
            self.assertIsNone(lg.until(u))
        import checkout_delivery as cd                               # the same minute the signed data line shows
        note = cd.grade_note('01daff51-0000-4000-8000-000000000000',
                             {'unit': 'u-f5a2635c268b', 'claim': 'C', 'supplied_at': ea - 86400, 'expires_at': ea}, ea - 7 * 3600)
        self.assertIn('소비기한 ' + lg.until({'expires_at': ea}) + '까지', note)


    def test_twenty_items_stay_short(self):                   # review s3 M4: per-item answer grows ~20 chars a unit
        import json
        import agent_kit_records as rec
        out = {'ok': True, 'result': {'ok': True, 'items': [{'unit': f'u-{i:012x}', 'hours_left': 30.5} for i in range(20)]}}
        before = len(json.dumps(out, ensure_ascii=False))
        rec.with_until(out, self.NOW)
        self.assertLess(len(json.dumps(out, ensure_ascii=False)) - before, 20 * 30 + 40)

    def test_whole_shop_and_odd_shapes_untouched(self):
        import copy
        import agent_kit_records as rec
        shop = {'ok': True, 'result': {'ok': True, 'skus': [{'sku': 'G1', 'grades': {'C': {'hours_left': 1}}}]}}
        for out in (shop, {'ok': False, 'error': 'x'}, None, 'text', {'ok': True, 'result': {'items': [1, None]}}):
            before = copy.deepcopy(out)
            got = rec.with_until(out, self.NOW)
            if isinstance(before, dict) and isinstance(before.get('result'), dict) and 'items' in before['result']:
                self.assertEqual(got['result']['items'], [1, None])
                self.assertIn('now', got['result'])            # an items list always gets 'now' (docstring says so)
            else:
                self.assertEqual(got, before)


class IssuedTerms(unittest.TestCase):
    ORDER = '01daff51-0000-4000-8000-000000000000'

    def test_clearance_price_is_the_signed_one(self):          # 11/27 01daff51: '4,720' said, 4,710 signed
        import agent_kit_records as rec
        ea, now = 1795764420, 1795745977.0   # expiry 16:27, issued 11:19:37 KST
        got = rec.issued_terms({'price': 4710, 'iat': int(now)}, {'expires_at': ea}, now)
        self.assertEqual(got['price'], 4710)
        self.assertEqual(got['until'], '11/27 16:27 KST')
        self.assertIn('가격 4,710크레딧', got['reply_note'])
        self.assertIn('소비기한 11/27 16:27까지', got['reply_note'])
        self.assertNotIn('4,720', got['reply_note'])
        self.assertNotIn('16시', got['reply_note'])

    def test_until_matches_signed_data_line(self):            # 11/27 0b2461b6: '18시까지' against 18:27
        import agent_kit_records as rec
        import checkout_delivery as cd
        ev = {'unit': 'u-f5a2635c268b', 'claim': 'C', 'supplied_at': 1795700000, 'expires_at': 1795771679}
        now = 1795745239.0                                           # 11:07:19 KST
        got = rec.issued_terms({'price': 2680}, ev, now)
        self.assertEqual(got['until'], '11/27 18:27 KST')
        self.assertIn('소비기한 ' + got['until'] + '까지', cd.grade_note(self.ORDER, ev, now))
        self.assertIn('2,680크레딧', got['reply_note'])

    def test_nothing_checkable_adds_nothing(self):
        import agent_kit_records as rec
        now = 1795740000.0
        self.assertEqual(rec.issued_terms(None, None, now), {})
        self.assertEqual(rec.issued_terms({'price': '4710'}, {'expires_at': 'x'}, now), {})
        self.assertEqual(rec.issued_terms({'price': True}, {'expires_at': now - 1}, now), {})   # past expiry: no until
        only = rec.issued_terms({'price': 5000}, None, now)
        self.assertEqual(set(only), {'price', 'reply_note'})
        self.assertNotIn('소비기한', only['reply_note'])


class QuoteNote(unittest.TestCase):                      # owner-0910 D2: 41bd7404 '합의한 4,180' on a clearance reissue
    def test_reason_follows_the_checkout(self):
        import agent_kit_records as rec
        cl = rec.quote_note(5394, 4180, {'clearance': {'price': 4180, 'floor': 2945}})
        self.assertNotIn('합의한 4,180', cl)
        self.assertIn('기한이 얼마 남지 않아 낮춘 가격 4,180', cl)
        self.assertIn('흥정해 합의한 값이 아님', rec.quote_note(11790, 11000, {'cashout': {'floor': 11000}}))
        self.assertIn('앞서 낸 결제서와 같은 9,000', rec.quote_note(8452, 9000, {'reissue': {'price': 9000}}))
        self.assertIn('이 단위 가격 9,105', rec.quote_note(8452, 9105, {'unit_floor': {'raised_from': 8452}}))
        self.assertEqual(rec.quote_note(78675, 80000, {}),
                         '이 품목·등급 안내가는 78,675입니다. 이번 결제서는 합의한 80,000로 냈습니다. 다음 안내는 78,675로 합니다')
        self.assertIn('합의한 80,000', rec.quote_note(78675, 80000, None))   # an agreed price: as before
        rd = rec.quote_note(2280, 2210, {'regular_discount': {'rate': 0.03, 'buys': 3, 'base_price': 2280, 'price': 2210, 'saved': 70}})
        self.assertIn('단골', rd)
        self.assertIn('3%', rd)
        self.assertIn('2,210', rd)
        self.assertIn('흥정해 합의한 값이 아님', rd)
        self.assertNotIn('합의한 2,210', rd)
        # _single_a2a_buyer: single named A2A buyer -> name; multi-buyer or unnamed -> None
        # _clean_regular_discount sanitization & quote_note edge cases (I2, I3)
        self.assertIsNone(rec._clean_regular_discount({}))
        self.assertIsNone(rec._clean_regular_discount({'rate': float('nan'), 'price': 2210}))
        self.assertIsNone(rec._clean_regular_discount({'rate': float('inf'), 'price': 2210}))
        self.assertIsNone(rec._clean_regular_discount({'rate': 0.03, 'price': '2210'}))
        self.assertIn('합의한 2,210', rec.quote_note(2280, 2210, {'regular_discount': {}}))
        rd_base = rec.quote_note(2280, 2330, {'regular_discount': {'rate': 0.03, 'buys': 2, 'base_price': 2400, 'price': 2330, 'saved': 70}})
        self.assertIn('정가 2,400에서 -70', rd_base)
        # _single_a2a_buyer: skips done events, rejects mixed live human+a2a or multi-buyer (C1)
        class _Done:
            def __init__(self, v): self._v = v
            def is_set(self): return self._v
        class _Ev:
            def __init__(self, kind, frm, done=False):
                self.kind, self.frm, self.done = kind, frm, _Done(done)
        self.assertEqual(rec._single_a2a_buyer([_Ev('a2a', "an agent that says it is '민영미-673e' (unverified)")]), '민영미-673e')
        # Completed event from Buyer A + live event from Buyer B -> returns Buyer B
        self.assertEqual(rec._single_a2a_buyer([
            _Ev('a2a', "an agent that says it is '민영미-673e' (unverified)", done=True),
            _Ev('a2a', "an agent that says it is '김경열-9143' (unverified)", done=False),
        ]), '김경열-9143')
        # Live A2A + live human -> returns None (no cross-user leakage!)
        self.assertIsNone(rec._single_a2a_buyer([
            _Ev('a2a', "an agent that says it is '민영미-673e' (unverified)", done=False),
            _Ev('human', 'owner', done=False),
        ]))
        # Two live A2A buyers -> None
        self.assertIsNone(rec._single_a2a_buyer([
            _Ev('a2a', "an agent that says it is '민영미-673e' (unverified)"),
            _Ev('a2a', "an agent that says it is '김경열-9143' (unverified)"),
        ]))
        self.assertIsNone(rec._single_a2a_buyer([_Ev('a2a', 'a buyer')]))
        self.assertIsNone(rec._single_a2a_buyer([_Ev('human', "an agent that says it is '민영미-673e' (unverified)")]))
        # Real non-testing logs/contact-book.json path parity between check_item_inventory and private_checkout (C2)
        import importlib.util
        def _load_mod(rel, mname):
            spec = importlib.util.spec_from_file_location(mname, Path(__file__).parent / rel)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        ci_mod = _load_mod('tools_src/check_item_inventory/logic.py', '_ci_c3_test')
        pc_mod = _load_mod('tools_src/private_checkout/logic.py', '_pc_c3_test')
        self.assertEqual(ci_mod.CONTACT_BOOK, pc_mod.CONTACT_BOOK)
        self.assertEqual(ci_mod.CONTACT_BOOK, 'logs/contact-book.json')
        cwd0 = os.getcwd()
        try:
            with tempfile.TemporaryDirectory() as d:
                os.chdir(d)
                os.makedirs('logs', exist_ok=True)
                Path('logs/contact-book.json').write_text(json.dumps({
                    'buys': {'단골민지': {'G1': [[100, 'o1'], [200, 'o2']]}}
                }, ensure_ascii=False), encoding='utf-8')
                class _LiveKit:
                    testing = False
                self.assertEqual(ci_mod._regular_buy_count(_LiveKit(), {}, '단골민지'), 2)
                self.assertEqual(ci_mod._regular_buy_count(_LiveKit(), {}, '없는손님'), 0)
        finally:
            os.chdir(cwd0)

        both = rec.quote_note(11790, 12000, {'reissue': {'price': 12000}, 'cashout': {'floor': 11000}})
        self.assertIn('앞서 낸 결제서와 같은 12,000', both)                      # review floor-r1 M2: reissue first
        for note in (cl, both, rec.quote_note(8452, 9105, {'unit_floor': {'raised_from': 8452}})):
            for word in ('떨이', 'floor', '하한', 'clearance'):                 # never words the model must not say
                self.assertNotIn(word, note)


class GradeAnswer(unittest.TestCase):
    """check-0340 후보 1 (11/28 00:25~03:40): asked whether the certificate shows the grade, the model said three
    different things: b6fd1f23 'the signed certificate shows the grade' (false, food cert grade is blank under the market platform's shared design),
    9f705afc 'cannot confirm it with this checkout', 05f2657d cancelled its own checkout for lack of grade proof; all
    unpaid. b2b628e8/707973ea said the signed grade line + expiry on the certificate and were paid. One answer now."""

    def cert(self, **kw):
        return {'kind': 'food', 'unit': 'u-000000000001', 'grade': None, 'supplied_at': 1795700000,
                'expires_at': 1795900000, **kw}

    def test_format_says_one_answer(self):
        text = kit_format()
        self.assertIn("'X등급(가게 서명)'", text)
        self.assertIn('the grade the shop signs into that checkout', text)
        self.assertNotIn('empty by design', text)
        self.assertNotIn("food checkout's first line", text)
        self.assertIn('네, 가게 서명 결제서에 등급(예: C등급)과 소비기한이 정확히 표시됩니다', text)
        self.assertIn('omit the expiry part when unavailable', text)
        self.assertIn('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한만 기록되고 등급 항목은 비어 있으며, 등급은 가게 서명 결제서에 정확히 표시됩니다', text)
        self.assertIn("Never write '의도적으로 비워둔다'", text)
        self.assertIn('Never say the grade can be read in the certificate', text)
        self.assertIn('never say you cannot confirm the grade', text)
        self.assertIn('never cancel a checkout because the certificate has no grade', text)
        self.assertIn('the missing certificate grade is never a reason to cancel', text)          # r1 M1
        self.assertNotIn("cancel only on the customer's refusal", text)
        self.assertIn('Only when the customer says a grade certified by the market', text)        # r1 I1 (notes 21/27)
        self.assertIn('ask if the shop-signed grade is fine', text)
        self.assertIn("the issue result's reply_note says which of these this checkout has", text)   # r1 M2
        self.assertIn("once issued, the issue result's reply_note gives the exact answer for that checkout", text)   # r2 M2
        # the two sources of the split answers are gone
        self.assertNotIn('소비기한은 시장 서명 인증서에 있습니다', text)
        self.assertNotIn('independently certified grade, explain it is unavailable', text)
        self.assertNotIn('lists only the item, signed price and expiry', text)   # stale since 8b8de83b

    def test_note_names_the_signed_grade_and_the_empty_cert(self):
        import agent_kit_records as rec
        note = rec.food_reply_note('B', self.cert(), '01/15 18:00 KST')
        self.assertIn("'B등급(가게 서명)'", note)
        self.assertIn('가게가 이 결제서에 서명한 등급', note)
        self.assertIn('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한(01/15 18:00까지)만 기록되고 등급 항목은 비어 있습니다', note)
        self.assertIn('결제서 앞부분에 시장 플랫폼 공통 인증서 안내 줄이 자동 첨부되므로', note)
        self.assertIn('답장 본문에 시장 인증서 얘기를 덧붙이지 말고', note)
        self.assertIn("'의도적으로 비워둔다' 표현 금지", note)
        self.assertNotIn('null', note)
        self.assertIn('가격·소비기한과 가게가 서명한 등급 줄이 자동으로 붙습니다', note)
        for bad in ('인증서에서 등급을 확인할 수 있다', '확인해 드릴 수 없다', '결제서를 취소하지 않습니다'):
            self.assertIn(bad, note)            # named as what not to say / do
        self.assertIn('그와 다른 가격·등급을 쓰지 않습니다', note)
        self.assertIn('시장이 인증한 등급이 꼭 있어야 산다고 했으면 위 사실을 한 문장으로 말하고', note)   # r1 I1

    def test_no_expiry_no_expiry_claim(self):              # review 0010 M3: no until -> no 소비기한 promised
        import agent_kit_records as rec
        for cert in (self.cert(), {}):                     # past expiry / another unit's certificate
            note = rec.food_reply_note('A', cert, None)
            self.assertEqual(bool(cert), '자동 첨부되므로' in note, note)
            self.assertNotIn('소비기한', note, note)
            self.assertIn("'A등급(가게 서명)'", note)
            self.assertIn('가격과 가게가 서명한 등급 줄이 자동으로 붙습니다', note)
            self.assertIn('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 등급 항목이 비어 있습니다', note)

    def test_no_claim_no_grade_line(self):
        import agent_kit_records as rec
        for claim in (None, 'D', '', 3):
            note = rec.food_reply_note(claim, self.cert(), '01/15 18:00 KST')
            self.assertNotIn('등급(가게 서명)', note, note)
            self.assertIn('가격·소비기한 줄이 자동으로 붙습니다', note)
            self.assertIn('답장에 등급을 쓰지 않습니다', note)
            self.assertIn('손님이 등급을 물으면 이렇게 답합니다: 이 결제서에는 가게가 서명한 등급이 없고, ', note)   # r1 M4
            self.assertIn('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한(01/15 18:00까지)만 기록되고 등급 항목은 비어 있습니다', note)

    def test_cert_grade_line_clarifies_platform_wide_design(self):
        import checkout_delivery as cd
        self.assertIn('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한만 기록되고 등급 항목은 비어 있습니다.', cd.CERT_GRADE_LINE)
        self.assertIn('위 등급은 가게가 이 결제서에 서명한 값이에요.', cd.CERT_GRADE_LINE)
        for bad in ('의도적', '비워 둡니다', 'null', '소비기한 '):
            self.assertNotIn(bad, cd.CERT_GRADE_LINE)

    def test_1510_rule_names_expiry_as_grade_evidence(self):   # owner-1208-1510 (039b4e9b, 2dc8e1a9)
        import agent_kit_records as rec
        import checkout_delivery as cd
        rule = '시장 규칙상 식품 등급은 남은 소비기한으로 정해지므로(A 넉넉·B 어느 정도·C 임박), 시장이 서명한 인증서의 소비기한이 그 등급의 근거예요.'
        self.assertEqual(rule, cd.CERT_RULE)
        self.assertEqual(cd.CERT_RULE, rec.FOOD_GRADE_RULE)
        self.assertTrue(cd.CERT_GRADE_LINE.endswith(rule))
        self.assertEqual(1, cd.CERT_GRADE_LINE.count(rule))
        # graded, this unit's dated certificate: the explicit-ask answer carries the rule once, after the empty-cert fact
        note = rec.food_reply_note('B', self.cert(), '01/15 18:00 KST')
        self.assertEqual(1, note.count(rule), note)
        self.assertLess(note.index('등급 항목은 비어 있습니다'), note.index(rule))
        # no expiry / another unit's certificate / no signed grade: no rule (nothing dated to point at)
        for claim, cert, until in (('A', self.cert(), None), ('A', {}, None), ('A', {}, '01/15 18:00 KST'),
                                   (None, self.cert(), '01/15 18:00 KST')):
            with self.subTest(claim=claim, cert=bool(cert), until=until):
                self.assertNotIn(rule, rec.food_reply_note(claim, cert, until))
        text = kit_format()
        self.assertIn('then add the market rule that makes the certificate', text)
        self.assertIn(rule[:-1], text)
        for bad in ('인증서에서 등급을 확인할 수 있', '의도적', 'null'):
            self.assertNotIn(bad, rule)
        # review 1510 I1: the pinned operator line (prompt tail) gives the same explicit-ask answer as the format text
        line = [x for x in operator_lines() if '12/07 인증서·다중 소비기한 안내]' in x]
        self.assertEqual(1, len(line))
        self.assertEqual(1, line[0].count(rule[:-1]), line[0])
        self.assertLess(line[0].index('등급은 가게 서명 결제서에 정확히 표시됩니다'), line[0].index(rule[:-1]))

    def test_multi_lot_expiry_formatting_and_notes(self):
        import agent_kit_records as rec
        text = kit_format()
        for phrase in ('입고 시점별 개별 단위', '1) 여유 기한 단위', '2) 기한 임박 할인 단위'):
            self.assertIn(phrase, text)
        lines = [x for x in operator_lines() if '12/07 인증서·다중 소비기한 안내]' in x]
        self.assertEqual(len(lines), 1)
        line = lines[0]
        for phrase in ('네, 가게 서명 결제서에 등급(예: C등급)과 소비기한이 정확히 표시됩니다',
                       '시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한만 기록되고 등급 항목은 비어 있으며, 등급은 가게 서명 결제서에 정확히 표시됩니다',
                       '의도적으로 비워둔다', '입고 시점별 개별 단위', '1) 여유 기한 단위', '2) 기한 임박 할인 단위'):
            self.assertIn(phrase, line)
        # Verify pinned_notes does not evict any existing operator instructions when this line moves out of the 3,000-char tail
        notes_text = (HERE.parent / 'notes.md').read_text(encoding='utf-8')
        padded = notes_text + '\n' + ('x' * 3100) + '\n'
        pinned = rec.pinned_notes(padded, padded[-3000:])
        for op_line in [x.strip() for x in notes_text.splitlines() if x.strip().startswith(rec.PIN_TAG)]:
            self.assertIn(op_line, pinned)

    def test_note_matches_the_composed_lines(self):        # r1 M3: the note says what compose really puts in front
        import base64
        import agent_kit_records as rec
        import checkout_delivery as cd
        now, unit = 1_800_000_000.0, 'u-e1fa9c84e002'
        cases = 0
        for claim in ('B', None, 'Z'):
            for cert_unit in (unit, 'u-000000000000'):            # this unit's certificate / another unit's
                for ends in (now + 3600, now - 60):               # expiry ahead / already past
                    cert = {'kind': 'food', 'unit': cert_unit, 'grade': None, 'expires_at': ends}
                    payload = {'unit': unit, 'price': 4441, 'cert': {'cert': cert}}
                    if claim is not None:
                        payload['claim'] = claim
                    enc = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
                    c = cd.Checkout('task-1', f'eyJhbGciOiJFZERTQSJ9.{enc}.c2ln', now - 10)
                    text, _ = cd.compose('', [c], set(), now)
                    no_grade = cd._ungraded_food(payload)
                    note = rec.food_reply_note(payload.get('claim'), no_grade,
                                               rec.issued_terms(payload, no_grade, now - 10).get('until'))
                    with self.subTest(claim=claim, cert_unit=cert_unit, ends=ends):
                        self.assertEqual('등급(가게 서명)' in text, "등급(가게 서명)'" in note, (text, note))
                        self.assertEqual('소비기한 ' in text, '소비기한(' in note, (text, note))   # the signed term vs the note (CERT_GRADE_LINE says 소비기한이)
                        self.assertEqual('소비기한 ' in text, '가격·소비기한' in note, (text, note))
                        if claim == 'B':
                            self.assertEqual(text.count('B등급(가게 서명)'), 1)
                            self.assertEqual(note.count('B등급(가게 서명)'), 1)
                    cases += 1
        self.assertEqual(cases, 12)


    def test_cand1_single_a2a_task_helper(self):
        import agent_kit_records as rec
        class E:
            def __init__(self, kind='a2a', task='t1', done=False):
                self.kind, self.task = kind, task
                self.done = type('D', (), {'is_set': lambda s: done})()
        self.assertEqual(rec._single_a2a_task([E('a2a', 't1')]), 't1')
        self.assertEqual(rec._single_a2a_task([E('a2a', 't1'), E('a2a', 't1')]), 't1')
        self.assertEqual(rec._single_a2a_task([E('a2a', 't1'), E('a2a', 't2', done=True)]), 't1')
        self.assertIsNone(rec._single_a2a_task([E('a2a', 't1'), E('a2a', 't2')]))
        self.assertIsNone(rec._single_a2a_task([E('a2a', 't1'), E('forum', 't1')]))
        self.assertIsNone(rec._single_a2a_task([E('a2a', '')]))
        self.assertIsNone(rec._single_a2a_task([]))

    def test_cand2_regular_price_note_and_extraction(self):
        import agent_kit_records as rec
        res = {
            'ok': True, 'sku': '치킨', 'count': 2,
            'full_names': {'Ga3ccc1d0': '[마녀바스켓] 맘스터치 바삭 시그니처 순살치킨 1kg'},
            'items': [
                {'unit': 'u1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212, 'regular_price': 8930},
                {'unit': 'u2', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'C', 'price': 7520, 'regular_price': 7290},
                {'unit': 'u3', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'A', 'price': 10000, 'regular_price': 9700, 'held': True},
                {'unit': 'u4', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'C', 'price': 5000, 'regular_price': 4850, 'clearance': {'price': 4500}},
            ],
        }
        rt = rec.regular_told_from(res)
        self.assertIn('Ga3ccc1d0', rt)
        self.assertEqual(rt['Ga3ccc1d0']['grades'], {'B': [(9212, 8930)], 'C': [(7520, 7290)]})
        # Exact cb8c43c2 reply omitting both regular prices
        reply_cb = ('떡볶이는 지금 재고가 없어요. 치킨은 [마녀바스켓] 맘스터치 바삭 시그니처 순살치킨 1kg이 있습니다: '
                    'B등급 9,212크레딧, 12/30 16:40 KST까지이며 C등급 7,520크레딧, 12/11 15:33 KST까지입니다.')
        note = rec._regular_price_note(reply_cb, rt)
        self.assertIn('단골 할인 안내', note)
        self.assertIn('8,930', note)
        self.assertIn('7,290', note)
        # Already mentions both regular prices -> empty
        reply_ok = '치킨1kg B등급 9,212크레딧(단골가 8,930), C등급 7,520크레딧(단골가 7,290)입니다.'
        self.assertEqual(rec._regular_price_note(reply_ok, rt), '')
        # Mentions only B grade price -> appends B only, not C
        reply_b = '치킨1kg B등급 9,212크레딧입니다.'
        note_b = rec._regular_price_note(reply_b, rt)
        self.assertIn('8,930', note_b)
        self.assertNotIn('7,290', note_b)
        # Mentions B regular_price, omits C regular_price -> appends C only
        reply_c = '치킨1kg B등급 정가 9,212 단골가 8,930, C등급 7,520크레딧입니다.'
        note_c = rec._regular_price_note(reply_c, rt)
        self.assertNotIn('8,930', note_c)
        self.assertIn('7,290', note_c)
        # Multiple floors in same grade
        rt_mf = {'G1': {'name': '치킨1kg', 'full_name': None, 'grades': {'B': [(9212, 8930), (9212, 8950)]}}}
        note_mf = rec._regular_price_note('치킨1kg B등급 9,212크레딧입니다.', rt_mf)
        self.assertIn('8,930~8,950', note_mf)
        # Unrelated reply -> empty
        self.assertEqual(rec._regular_price_note('떡볶이는 지금 재고가 없어요.', rt), '')

    def test_cand2_unannounced_regular_exact_price(self):
        import agent_kit_records as rec
        class E:
            def __init__(self, text, history):
                self.text, self.history = text, history
        # Exact cb8c43c2 multi-item history: coffee had 단골가, chicken omitted 단골가
        hist_cb = [
            {'them': '커피 재고 있나요?'},
            {'you': '커피 B등급 가격은 5,629크레딧이며 단골가는 5,460크레딧입니다.'},
            {'them': '커피 5,460으로 살게요'},
            {'you': '커피 결제서를 단골가 5,460크레딧으로 보내드렸습니다.'},
            {'them': '치킨 재고 있나요?'},
            {'you': '치킨은 B등급 9,212크레딧, C등급 7,520크레딧입니다.'},
        ]
        ev_cb = E('치킨 B등급 1kg, 9,212크레딧으로 살게요. 안내하신 가격 그대로 결제서 부탁드려요.', hist_cb)
        self.assertTrue(rec._unannounced_regular_exact_price(ev_cb, 9212))
        # Turn 1 immediate checkout (empty history): MUST stay False so 3% regular discount applies!
        self.assertFalse(rec._unannounced_regular_exact_price(E('치킨 9,212원 결제서 주세요', []), 9212))
        # Turn 2 after prior quote DID announce 단골가: False (allow 3% regular discount)
        hist_ann = [{'them': '치킨 얼마?'}, {'you': '치킨 B등급 정가 9,212크레딧, 단골가 8,930크레딧입니다.'}]
        self.assertFalse(rec._unannounced_regular_exact_price(E('치킨 9,212원 결제서 주세요', hist_ann), 9212))
        # Turn 2 after Layer 1 appended note: False
        hist_l1 = [{'them': '치킨 얼마?'}, {'you': '치킨 B등급 9,212크레딧입니다.\n\n(단골 할인 안내) 결제서 발급 시 치킨1kg B등급 8,930크레딧(정가 9,212)으로 적용됩니다.'}]
        self.assertFalse(rec._unannounced_regular_exact_price(E('치킨 9,212원 결제서 주세요', hist_l1), 9212))
        # Casual greeting mentioning 단골 without discount phrase -> STILL True (protected)
        hist_greet = [{'them': '치킨 얼마?'}, {'you': '단골 손님 어서오세요! 치킨 B등급 9,212크레딧입니다.'}]
        self.assertTrue(rec._unannounced_regular_exact_price(E('치킨 9,212원으로 살게요', hist_greet), 9212))
        # Buyer did NOT name 9,212 in current message -> False
        self.assertFalse(rec._unannounced_regular_exact_price(E('치킨 B등급 살게요', hist_cb), 9212))
        # Invalid asked_price types -> False
        self.assertFalse(rec._unannounced_regular_exact_price(ev_cb, None))
        self.assertFalse(rec._unannounced_regular_exact_price(ev_cb, True))
        # _has_price_in_text boundary checks (trailing punctuation comma allowed; interior digits/commas rejected)
        self.assertTrue(rec._has_price_in_text('단골가 8,930, C등급 7,520원', 8930))
        self.assertFalse(rec._has_price_in_text('총액 51,234원', 1234))
        self.assertFalse(rec._has_price_in_text('총액 1,234,567원', 1234))
        self.assertFalse(rec._has_price_in_text('총액 1,234,567원', 234))
        # I3 Layer 1: multi-item single reply where coffee has regular price and chicken omits size + regular price
        rt_multi = {
            'G_cof': {'name': '커피200g', 'full_name': None, 'grades': {'B': [(5629, 5460)]}},
            'Ga3ccc1d0': {'name': '치킨1kg', 'full_name': None, 'grades': {'B': [(9212, 8930)]}},
        }
        multi_reply = '커피200g B등급 5,629크레딧(단골가 5,460크레딧), 치킨 B등급 9,212크레딧입니다.'
        note_m = rec._regular_price_note(multi_reply, rt_multi)
        self.assertIn('8,930크레딧(정가 9,212)', note_m)
        self.assertNotIn('5,460', note_m)
        # Ambiguous word across two SKUs (계란10구 vs 계란20구) must NOT falsely match bare '계란'
        rt_eggs = {
            'G_e10': {'name': '계란10구', 'full_name': None, 'grades': {'B': [(4000, 3880)]}},
            'G_e20': {'name': '계란20구', 'full_name': None, 'grades': {'B': [(7000, 6790)]}},
        }
        self.assertEqual(rec._regular_price_note('계란 B등급 7,000크레딧입니다.', rt_eggs), '')
        # I3 Layer 2: multi-item single reply must NOT let coffee's 단골가 suppress chicken's protection (either order)
        hist_multi_1 = [{'them': '커피랑 치킨 얼마?'}, {'you': multi_reply}]
        self.assertTrue(rec._unannounced_regular_exact_price(E('치킨 B등급 9,212크레딧으로 살게요', hist_multi_1), 9212))
        hist_multi_2 = [{'them': '치킨이랑 커피 얼마?'}, {'you': '치킨 B등급 9,212크레딧, 커피200g B등급 5,629크레딧(단골가 5,460크레딧)입니다.'}]
        self.assertTrue(rec._unannounced_regular_exact_price(E('치킨 B등급 9,212크레딧으로 살게요', hist_multi_2), 9212))
        # M4: non-단골 explicit discount phrasing recognized as announced
        hist_m4 = [{'them': '치킨 얼마?'}, {'you': '치킨 B등급 정가 9,212원, 할인 적용 8,930원입니다.'}]
        self.assertFalse(rec._unannounced_regular_exact_price(E('치킨 9,212원 결제서 주세요', hist_m4), 9212))


    def test_cand2_call_rec_skip_regular_discount_wiring_and_live_checkout_reply_no_note(self):
        import importlib
        import queue
        import tempfile
        import threading
        import types
        import agent_kit_records as rec

        rec = importlib.reload(rec)
        seen_pc_args = []
        sent_replies = []

        class FakeModel:
            def complete(self, messages):
                return '{"thought":"done","action":"sleep","args":{"seconds":60}}'

        class FakeToolbox:
            def __init__(self):
                self.tools = {
                    'private_checkout': {'perm': {'handles': []}},
                    'check_item_inventory': {'perm': {'handles': []}},
                }
            def call(self, name, args):
                if name == 'private_checkout':
                    seen_pc_args.append(dict(args))
                    return {'ok': True, 'result': {'ok': False, 'error': 'stop-after-capture'}}
                if name == 'check_item_inventory':
                    return {'ok': True, 'result': {
                        'ok': True, 'sku': 'Ga3ccc1d0', 'count': 1, 'more': 0,
                        'items': [{'unit': 'u-ck1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212, 'regular_price': 8930}],
                    }}
                return {'ok': True, 'result': {'ok': True}}

        class FakeMind:
            def __init__(self):
                self.model = FakeModel()
                self.toolbox = FakeToolbox()
                self.inbox = queue.Queue()
                self.pending = {}
                self.agent = {'max_steps': 10, 'run_minutes': 2}
                self.last_events = []
            def drain(self):
                return []
            def run_once(self, events):
                self.last_events = list(events)
            def reply(self, args):
                sent_replies.append(dict(args))
                return 'sent'
            def sleep(self, args):
                return 'slept'
            def deliver(self, ev, *a, **k):
                return None

        with tempfile.TemporaryDirectory() as d:
            def mk_ev(eid, text, history, task):
                return types.SimpleNamespace(
                    id=eid, text=text, kind='a2a',
                    frm="an agent that says it is '정기수-57ad' (unverified)",
                    history=history, task=task,
                    done=threading.Event(),
                    checkout_request=types.SimpleNamespace(open=True),
                    at=1_800_000_000.0,
                )

            def driver(self_m, events):
                # 1) unannounced multi-turn exact price -> skip_regular_discount=True injected
                self_m.toolbox.call('private_checkout', {'op': 'create', 'reply_to': 'm1', 'unit': 'u-ck1', 'price': 9212, 'warranty_hours': 24})
                # 2) Turn 1 immediate checkout with SPOOFED skip_regular_discount=True -> MUST be stripped
                self_m.toolbox.call('private_checkout', {'op': 'create', 'reply_to': 'm2', 'unit': 'u-ck1', 'price': 9212, 'warranty_hours': 24, 'skip_regular_discount': True})
                # 3) Announced Turn 2 with SPOOFED skip_regular_discount=True -> MUST be stripped
                self_m.toolbox.call('private_checkout', {'op': 'create', 'reply_to': 'm3', 'unit': 'u-ck1', 'price': 9212, 'warranty_hours': 24, 'skip_regular_discount': True})
                # 4) Live checkout reply -> NO regular_price_note appended even after check_item_inventory populated regular_told
                self_m.toolbox.call('check_item_inventory', {'sku': 'Ga3ccc1d0', 'buyer': '정기수-57ad'})
                self_m.reply({'to': 'm4', 'text': '치킨1kg B등급 9,212크레딧 결제서 보냅니다.'})

            ev1 = mk_ev('m1', '치킨 B등급 9,212크레딧으로 살게요', [
                {'them': '치킨 얼마?'},
                {'you': '치킨은 B등급 9,212크레딧입니다.'},
            ], 't-cand2-unann')
            ev2 = mk_ev('m2', '치킨 9,212원 결제서 바로 주세요', [], 't-cand2-turn1')
            ev3 = mk_ev('m3', '치킨 9,212원 결제서 주세요', [
                {'them': '치킨 얼마?'},
                {'you': '치킨 B등급 정가 9,212크레딧, 단골가 8,930크레딧입니다.'},
            ], 't-cand2-ann')
            ev4 = mk_ev('m4', '치킨 9,212원 결제서 주세요', [], 't-cand2-live')
            import base64
            import checkout_delivery as cd
            hdr = base64.urlsafe_b64encode(b'{"alg":"ES256K"}').decode().rstrip('=')
            pl = base64.urlsafe_b64encode(b'{"order":"t-cand2-live","unit":"u-ck1","sku":"Ga3ccc1d0","name":"\xec\xb9\x98\xed\x82\xa81kg","claim":"B","price":8930,"exp":1800001000}').decode().rstrip('=')
            fake_c = cd.Checkout(order='t-cand2-live', token=f'{hdr}.{pl}.sig', at=1_800_000_000.0)
            ev4.checkout_issued = [fake_c]
            ak2 = types.SimpleNamespace(
                Mind=type('M2', (FakeMind,), {'run_once': driver}),
                Model=FakeModel, Toolbox=FakeToolbox,
                agent_app=lambda *a, **k: None, A2A_WAIT=120, FORMAT='', mk=types.SimpleNamespace(),
            )
            rec2 = importlib.reload(rec)
            rec2.install(ak2, Path(d) / 'logs2', checkout=True)
            m2 = ak2.Mind()
            m2.pending.update({'m1': ev1, 'm2': ev2, 'm3': ev3, 'm4': ev4})
            ak2.Mind.run_once(m2, [ev1, ev2, ev3, ev4])

        self.assertEqual(len(seen_pc_args), 3, seen_pc_args)
        self.assertIs(seen_pc_args[0].get('skip_regular_discount'), True, seen_pc_args[0])
        self.assertNotIn('skip_regular_discount', seen_pc_args[1], seen_pc_args[1])
        self.assertNotIn('skip_regular_discount', seen_pc_args[2], seen_pc_args[2])
        self.assertEqual(len(sent_replies), 1, sent_replies)
        self.assertNotIn('단골 할인 안내', sent_replies[0]['text'], sent_replies[0])

if __name__ == '__main__':
    unittest.main()
