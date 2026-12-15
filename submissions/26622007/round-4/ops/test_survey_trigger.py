"""Tests for ops/survey_trigger.py (12/01 #14815 follow-up: '산' at the payment, '안 산' at an expired checkout or a
first no and gone, one a day across paths, narrow stop words), offline. Also runs under /usr/bin/python3 (3.9).
Run: python3 -I ops/test_survey_trigger.py"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import survey_trigger as st  # noqa: E402
import survey_harness as sh  # noqa: E402

T0 = 1_800_000_000
FROM = "an agent that says it is '%s' (unverified: anyone can claim a name), over A2A"
ANON = 'an agent that did not say who it is, over A2A'


def sale(order, co, ts=T0, sku='G1'):
    return {'ts': ts, 'order': order, 'checkout_order': co, 'sku': sku, 'tx_hash': '0x' + order, 'sealed': True}


def msg(task, who, ts=T0 - 300, text='두부 있어요?'):
    return {'dir': 'in', 'kind': 'a2a', 'from': FROM % who if who else ANON, 'text': text, 'task': task, 'ts': ts}


class Stop(unittest.TestCase):
    def test_narrow_stop_words(self):                                          # review N1
        for t in ('안내는 괜찮았는데 가격이 비싸요', '안내 괜찮았어요', '설문은 괜찮은데 가격이 비싸요',   # review r2 I1
                  '응답을 못 받겠어서 아쉬워요', '답장을 못 받을게요 걱정했는데 빨랐어요', '질문이 괜찮았어요 가격은 비싸요',
                  '그만큼 싸서 좋아요', '가격 그만하면 괜찮아요', '상품 사양 설명이 자세해서 좋아요',
                  '아쉬운 건 기다리는 게 싫어요', '포장이 필요 없이 과해요', 'one-stop 쇼핑', '아쉬운 점은 없어요',
                  '네 좋아요', '답을 받지 않아서 아쉬웠어요', '좋은 점은 빨라요, 아쉬운 건 사양 정보가 적어요',
                  # review 1201 r3 m1: a noun other than 알림·연락·안내·질문·설문 before (안|못) 받, no thanks in an answer
                  '결제서를 못 받겠어요', '거스름돈 못 받겠어요', '영수증 못 받겠습니다', 'No thanks, 좋은 점은 빨라요',
                  '안내는 괜찮았는데 가격이 비싸요', '설문 괜찮아요, 좋은 점은 친절함', '물건을 못 받았어요',
                  'No thank you, 좋은 점은 빨라요', '결제서를 안 받을게요 대신 계좌로', '물건을 안 받을게요 환불해 주세요',
                  '택배 못 받을까 걱정했어요', '답 안 할게요 했는데 그래도 좋았어요', '안내는 사양 설명이 좋았어요'):
            self.assertFalse(st.is_stop(t), t)
        for t in ('그만', '그만요', '이제 그만 보내세요', '그만 좀 하세요', '보내지 마세요', '원치 않아요', '수신 거부',
                  'STOP', 'stop.', '싫어요', '필요 없어요', '사양할게요', '알림 받지 않겠습니다', '연락하지 마세요',
                  '그만 물어보세요', '아뇨 됐습니다 그만 물어보세요', '이제 그만해도 돼요', '안 받을게요', '질문 사양할게요',
                  '알림 안 받을게요', '설문은 됐어요', '앙케이트 그만',
                  'no thanks', 'No thank you', 'no thank you.',           # review M4, stopn1 I1
                  '알림을 안 받을게요', '연락을 안 받을게요', '안내를 안 받을게요', '설문을 안 할게요',   # stopn1 I1
                  '이런 연락은 안 받을래요', '질문을 안 받겠습니다', '답을 안 할래요', '알림이 안 받을게요',
                  # review 1201 r3 m1: missed stops
                  '안내는 사양할게요', '설문 안 할게요', '답 안 할게요', '앞으로 이런 연락 안 받을래요', '설문 같은 건 사양',
                  '이제 안 받을게요', '앞으로 알림 안 받겠습니다', '이런 안내 안 받을게요', '질문 안 받겠습니다',
                  '알림 안 받을래요', 'No thanks.'):
            self.assertTrue(st.is_stop(t), t)

    def test_same_pattern_in_the_forged_tool(self):
        src = (HERE / 'restock_shoutout' / 'logic.py').read_text(encoding='utf-8')
        ns = {}
        start = src.index('SURVEY_STOP = re.compile(')
        end = src.index('def survey_stop(text):')
        exec('import re\n' + src[start:end], ns)
        self.assertEqual(ns['SURVEY_STOP'].pattern, st.STOP.pattern)
        self.assertEqual(ns['SURVEY_SHORT_NO'].pattern, st.SHORT_NO.pattern)

    def test_one_question_no_consent(self):
        self.assertEqual(st.SURVEY_Q, '솔직하게, 우리 가게 좋은 점 하나랑 아쉬운 점 하나만 알려 주실래요?')
        src = (HERE / 'survey_trigger.py').read_text(encoding='utf-8')
        self.assertNotIn('알려 드려도 될까요', src)
        self.assertNotIn('연락처를', src)


class Pending(unittest.TestCase):
    def test_sale_is_owed_a_bought_survey_named_or_by_conversation(self):
        issued = [{'event': 'issued', 'order': 't-kim', 'buyer': '김씨-0001'}]
        msgs = [msg('t-kim', '김씨-0001'), msg('t-anon', None), {'dir': 'in', 'kind': 'app', 'from': 'a person in your app',
                                                                  'task': 't-app', 'ts': T0 - 100}]
        sales = [sale('o1', 't-kim'), sale('o2', 't-kim-2', T0 + 5), sale('o3', 't-anon'), sale('o4', 't-app'),
                 dict(sale('o5', 't-x'), tx_hash=None)]
        p = st.build_pending(sales, issued, msgs, [], [], [], T0 + 60)
        self.assertEqual([(x['kind'], x['customer'], x['conversation'], x['ref']) for x in p],
                         [('산', '김씨-0001', 't-kim', 'sale:o1'), ('산', None, 't-anon', 'sale:o3'),
                          ('산', '김씨-0001', 't-kim', 'sale:o2')])  # by time; the app guest and an unsettled row: none
        # an ask at or after the sale (any path, op bought included) covers every sale of that customer
        asked = [{'ts': T0 + 30, 'status': 'asked', 'customer': '김씨-0001', 'kind': '산', 'channel': 'reply'}]
        p = st.build_pending(sales, issued, msgs, [], [], asked, T0 + 60)
        self.assertEqual([x['ref'] for x in p], ['sale:o3'])
        # an ask the day before does not; older than a day: dropped
        old = [dict(asked[0], ts=T0 - 86000)]
        self.assertEqual(len(st.build_pending(sales, issued, msgs, [], [], old, T0 + 60)), 3)
        self.assertEqual(st.build_pending(sales, issued, msgs, [], [], [], T0 + st.PENDING_TTL + 10), [])

    def test_expired_checkout_and_first_no_then_gone_are_owed_a_not_bought_survey(self):
        lost = [{'ts': T0, 'customer': '최씨-0002', 'by': 'lost_deal_auto', 'order': 't-choi', 'sku': 'G2'},
                {'ts': T0, 'customer': '(익명)', 'by': 'lost_deal_auto', 'order': 't-a2-3', 'sku': 'G2'},
                {'ts': T0, 'customer': '박씨', 'by': 'restock_shoutout', 'order': None, 'sku': 'G2'}]
        p = st.build_pending([], [], [], lost, [], [], T0 + 60)
        self.assertEqual([(x['kind'], x['customer'], x['conversation'], x.get('lost_order')) for x in p],
                         [('안 산', '최씨-0002', 't-choi', 't-choi'), ('안 산', None, 't-a2', 't-a2-3')])
        per = [{'ts': T0, 'customer': '한씨-0003', 'sku': 'G3', 'step': 'reoffer'},
               {'ts': T0, 'customer': None, 'sku': 'G3', 'step': 'reoffer', 'conversation': 't-anon'},
               {'ts': T0, 'customer': None, 'sku': 'G3', 'step': 'reoffer'},                 # old row: no conversation
               {'ts': T0, 'customer': '장씨-0004', 'sku': 'G4', 'step': 'reoffer'},
               {'ts': T0 + 60, 'customer': '장씨-0004', 'sku': 'G4', 'step': 'close'},         # its second no: asked there
               {'ts': T0, 'customer': '오씨-0005', 'sku': 'G5', 'step': 'reoffer'}]
        sales = [sale('o9', 't-oh', T0 + 120)]
        issued = [{'event': 'issued', 'order': 't-oh', 'buyer': '오씨-0005'}]
        self.assertEqual([x for x in st.build_pending([], [], [], [], per, [], T0 + 600) if x['ref'].startswith('left:')], [])
        p = st.build_pending(sales, issued, [], [], per, [], T0 + st.LEFT_AFTER + 1)
        self.assertEqual(sorted((x['kind'], x['customer'] or x['conversation']) for x in p),
                         [('산', '오씨-0005'), ('안 산', 't-anon'), ('안 산', '한씨-0003')])   # 오씨 bought after: '산' only
        # still talking (a message after the re-offer, within LEFT_AFTER): not yet
        msgs = [msg('t-han', '한씨-0003', T0 + st.LEFT_AFTER - 10)]
        p = st.build_pending([], [], msgs, [], per[:1], [], T0 + st.LEFT_AFTER + 1)
        self.assertEqual(p, [])
        p = st.build_pending([], [], msgs, [], per[:1], [], T0 + 2 * st.LEFT_AFTER)
        self.assertEqual([x['customer'] for x in p], ['한씨-0003'])

    def test_first_scan_starts_now_no_backfill(self):                         # review I1
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'logs'))
            with open(os.path.join(d, 'logs', 'sales.jsonl'), 'w', encoding='utf-8') as f:
                f.write(json.dumps(sale('o-old', 't-a', T0 - 3600)) + '\n')
            self.assertEqual(st.scan(d, T0), 0)                                  # a sale before the trigger: not owed
            with open(os.path.join(d, 'logs', 'sales.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps(sale('o-new', 't-b', T0 + 60)) + '\n')
            self.assertEqual(st.scan(d, T0 + 120), 1)
            self.assertEqual([p['ref'] for p in st.read_pending(d)], ['sale:o-new'])
            with open(os.path.join(d, st.PENDING), 'w', encoding='utf-8') as f:
                f.write('{broken')
            self.assertEqual(st.scan(d, T0 + 240), 0)                            # unreadable: restarts from now

    def test_lost_deal_after_a_left_ask_is_covered(self):                     # review M1
        per = [{'ts': T0, 'customer': '한씨-0003', 'sku': 'G3', 'step': 'reoffer'}]
        asked = [{'ts': T0 + st.LEFT_AFTER + 60, 'status': 'asked', 'customer': '한씨-0003', 'kind': '안 산',
                  'ref': 'left:한씨-0003:G3:%d' % T0}]
        lost = [{'ts': T0 + 4000, 'customer': '한씨-0003', 'by': 'lost_deal_auto', 'order': 't-han', 'sku': 'G3',
                 'issued_at': T0 - 5}]
        self.assertEqual(st.build_pending([], [], [], lost, per, asked, T0 + 86400 + 4100), [])
        self.assertEqual(len(st.build_pending([], [], [], lost, per, [], T0 + 4100)), 2)

    def test_scan_writes_the_file_and_one_trace_line_per_new_ref(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'logs'))
            with open(os.path.join(d, st.PENDING), 'w', encoding='utf-8') as f:
                json.dump({'since': T0 - 100, 'pending': []}, f)
            with open(os.path.join(d, 'logs', 'sales.jsonl'), 'w', encoding='utf-8') as f:
                f.write(json.dumps(sale('o1', 't-kim')) + '\n')
            with open(os.path.join(d, 'logs', 'checkouts.jsonl'), 'w', encoding='utf-8') as f:
                f.write(json.dumps({'event': 'issued', 'order': 't-kim', 'buyer': '김씨-0001'}) + '\n')
            self.assertEqual(st.scan(d, T0 + 60), 1)
            self.assertEqual(st.scan(d, T0 + 180), 1)
            self.assertEqual([p['ref'] for p in st.read_pending(d)], ['sale:o1'])
            trace = Path(d, 'logs', 'survey-trigger.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(trace), 1)
            self.assertNotIn('김씨', trace[0])                                       # no name in the trace


class Reply(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.d, 'logs'))
        st._HELD.clear()                                                  # in flight: per process, not per test dir

    def pend(self, *rows):
        with open(os.path.join(self.d, st.PENDING), 'w', encoding='utf-8') as f:
            json.dump({'ts': T0, 'pending': list(rows)}, f, ensure_ascii=False)

    def log(self):
        p = os.path.join(self.d, st.LOG)
        return [json.loads(x) for x in open(p, encoding='utf-8')] if os.path.exists(p) else []

    def add_log(self, row):
        with open(os.path.join(self.d, st.LOG), 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def test_next_reply_of_a_named_customer_gets_one_line_once_a_day(self):
        self.pend({'ref': 'left:김씨-0001:G2:1', 'kind': '안 산', 'customer': '김씨-0001', 'conversation': 't-old',
                   'sku': 'G2', 'ts': T0 - 7200},
                  {'ref': 'sale:o1', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't-old', 'sku': 'G1', 'ts': T0 - 600})
        # review I2: a stock answer in a new conversation before its checkout gets nothing
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-new', '두부 B등급 3,200크레딧 있어요.', '두부 있어요?', T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-new', '두부 있어요.', '', T0, had_checkout=lambda: False))
        got = st.take_for_reply(self.d, FROM % '김씨-0001', 't-new', '네, 고마워요.', '결제했어요', T0, had_checkout=lambda: True,
                                item_name={'G1': '[국산콩] 두부 300g / 찌개용'}.get)
        self.assertEqual(got[0], '\n\n오늘 16:50에 사신 두부 300g, 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)   # survey-1202, P6
        self.assertEqual(got[1]['item'], '두부 300g')
        self.assertEqual((got[1]['kind'], got[1]['ref'], got[1]['channel']), ('산', 'sale:o1', 'next_reply'))  # '산' first
        self.assertEqual(self.log(), [])                                  # 12/02: nothing until the reply went
        self.assertTrue(st.commit(self.d, got[1], True, T0 + 2))
        self.assertEqual([(r['status'], r['ts'], r['decided_ts']) for r in self.log()], [('asked', T0 + 2, T0)])
        self.assertNotIn('_held', self.log()[0])
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-new', '네', '', T0 + 60, checkout_now=True))   # once a day
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-new', '네', '', T0 + 86400 + 1, checkout_now=True))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '이씨-0002', 't-new', '네', '', T0, checkout_now=True))   # someone else

    def test_after_an_earlier_checkout_or_in_the_paid_conversation_soon_after(self):   # review I2, I1, M6
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't-paid', 'ts': T0 - 600},
                  {'ref': 'sale:o2', 'kind': '산', 'customer': '최씨-0002', 'conversation': 't-c', 'sku': 'G2', 'ts': T0 - 600},
                  {'ref': 'sale:o3', 'kind': '산', 'customer': '한씨-0003', 'conversation': 't-h', 'ts': T0 - st.NEXT_REPLY_TTL - 1},
                  {'ref': 'sale:o4', 'kind': '산', 'customer': '오씨-0004', 'conversation': 't-o', 'ts': T0 - 600})
        self.assertTrue(st.take_for_reply(self.d, FROM % '김씨-0001', 't-paid', '네, 고마워요', '잘 받았어요', T0))
        self.assertTrue(st.take_for_reply(self.d, FROM % '최씨-0002', 't-x', '네', '', T0, had_checkout=lambda: True,
                                          item_name=lambda s: '두부'))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '한씨-0003', 't-h', '네', '', T0, checkout_now=True))   # 6 h on
        self.assertIsNone(st.take_for_reply(self.d, FROM % '오씨-0004', 't-o', 'x' * 3300, '', T0, checkout_now=True))  # too long

    def test_limits_shared_with_the_other_paths_and_stops(self):
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't1', 'ts': T0 - 600},
                  {'ref': 'sale:o2', 'kind': '산', 'customer': '최씨-0002', 'conversation': 't2', 'ts': T0 - 600},
                  {'ref': 'sale:o3', 'kind': '산', 'customer': '한씨-0003', 'conversation': 't3', 'ts': T0 - 600},
                  {'ref': 'sale:o4', 'kind': '산', 'customer': '오씨-0004', 'conversation': 't4', 'sku': 'G4', 'ts': T0 - 600})
        self.add_log({'ts': T0 - 3000, 'status': 'asked', 'customer': '김씨-0001', 'kind': '지난', 'channel': 'a2a'})
        self.add_log({'ts': T0 - 9 * 86400, 'status': 'opt_out', 'customer': '최씨-0002', 'channel': 'a2a'})
        with open(os.path.join(self.d, 'shoutout.json'), 'w', encoding='utf-8') as f:
            json.dump({'customers': {'한씨-0003': {'opt_out': T0 - 10}}}, f, ensure_ascii=False)
        for who in ('김씨-0001', '최씨-0002', '한씨-0003'):
            self.assertIsNone(st.take_for_reply(self.d, FROM % who, 't9', '네', '', T0, checkout_now=True), who)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '오씨-0004', 't9', '네', '이제 그만 보내세요', T0, checkout_now=True))   # its own stop
        self.assertIsNone(st.take_for_reply(self.d, FROM % '오씨-0004', 't9', '네 ' + st.SURVEY_Q, '', T0, checkout_now=True))    # already there
        self.assertTrue(st.take_for_reply(self.d, FROM % '오씨-0004', 't9', '네', '고마워요', T0, had_checkout=lambda: True,
                                          item_name=lambda s: '두부'))
        with open(os.path.join(self.d, 'shoutout.json'), 'w', encoding='utf-8') as f:
            f.write('{broken')
        self.pend({'ref': 'sale:o5', 'kind': '산', 'customer': '정씨-0005', 'conversation': 't5', 'ts': T0 - 600})
        self.assertIsNone(st.take_for_reply(self.d, FROM % '정씨-0005', 't5', '네', '', T0, checkout_now=True))   # opt_out unreadable

    def test_bought_ask_same_day_named_never_with_a_checkout(self):
        """survey-1202 (대표님 #14935): pending-1240's 30 min window let no '산' ask through after 13:24 (the kit learns of
        a payment 2-11 min late and buyers come back later in a new conversation). Now: the buyer's next reply with no
        checkout on the sale's KST day, in any conversation, with the bought item named; never with a checkout."""
        names = {'Ge7c7a1f6': '[유한킴벌리] 크리넥스 3겹 데코앤소프트 30m 30롤 / 화장지', 'G5c96ee78': '실큰두부 300g'}.get
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': '김진자-7fe0', 'conversation': 't-a', 'sku': 'Ge7c7a1f6',
                   'ts': T0 - 3600 - 24 * 60},
                  {'ref': 'sale:o2', 'kind': '산', 'customer': '여규민-323e', 'conversation': 't-b', 'sku': 'G5c96ee78',
                   'ts': T0 - 23 * 60},
                  {'ref': 'sale:o3', 'kind': '산', 'customer': '간경자-6a3b', 'conversation': 't-c', 'sku': 'Gnoname',
                   'ts': T0 - 90 * 60},
                  {'ref': 'sale:o5', 'kind': '산', 'customer': '박씨-0005', 'conversation': 't-e', 'sku': 'G5c96ee78',
                   'ts': T0 - 17 * 3600 - 1},                            # 23:59:59 the day before (T0 is 17:00 KST)
                  {'ref': 'lost:o4', 'kind': '안 산', 'customer': '한씨-0003', 'conversation': 't-d', 'ts': T0 - 600})
        # never with a checkout, named or not
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김진자-7fe0', 't-n', '김 C 결제서예요.', '김 주세요', T0,
                                            checkout_now=True, item_name=names))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '여규민-323e', 't-n', '두부 B 결제서예요.', '두부 주세요', T0,
                                            checkout_now=True, item_name=names))
        # 1 h 24 min on, a stock answer in a new conversation with no checkout before it: asked, the item named
        got = st.take_for_reply(self.d, FROM % '김진자-7fe0', 't-n', '김은 지금 없어요.', '김 있어요?', T0, item_name=names,
                                had_checkout=lambda: False)
        self.assertEqual(got[0], '\n\n오늘 15:36에 사신 크리넥스 3겹 데코앤소프트 30m, 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)
        self.assertEqual((got[1]['kind'], got[1]['ref'], got[1]['item']), ('산', 'sale:o1', '크리넥스 3겹 데코앤소프트 30m'))
        self.assertTrue(st.commit(self.d, got[1], True, T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김진자-7fe0', 't-m', '네', '', T0 + 60, item_name=names))  # once a day
        self.assertEqual(st.strip_q('김은 지금 없어요.' + got[0]), '김은 지금 없어요.')
        # no name known: not outside the sale's own conversation; in it, asked plainly as before
        self.assertIsNone(st.take_for_reply(self.d, FROM % '간경자-6a3b', 't-n', '네', '', T0, item_name=names,
                                            had_checkout=lambda: True))
        got = st.take_for_reply(self.d, FROM % '간경자-6a3b', 't-c', '네', '잘 받았어요', T0, item_name=names)
        self.assertEqual((got[0], got[1]['ref']), ('\n\n' + st.SURVEY_Q, 'sale:o3'))
        # yesterday's sale (KST day) is not owed today, even within 24 h
        self.assertIsNone(st.take_for_reply(self.d, FROM % '박씨-0005', 't-n', '네', '', T0, item_name=names,
                                            had_checkout=lambda: True))
        # a '안 산' still waits for that conversation's checkout
        self.assertIsNone(st.take_for_reply(self.d, FROM % '한씨-0003', 't-n', '네', '고마워요', T0, item_name=names,
                                            had_checkout=lambda: False))
        got = st.take_for_reply(self.d, FROM % '한씨-0003', 't-n', '네', '고마워요', T0, had_checkout=lambda: True)
        self.assertEqual((got[0], got[1]['kind']), ('\n\n' + st.SURVEY_Q, '안 산'))
        # the opt-outs and the customer's own stop still hold for a named '산'
        self.assertIsNone(st.take_for_reply(self.d, FROM % '여규민-323e', 't-n', '네', '이제 그만 보내세요', T0, item_name=names))
        self.add_log({'ts': T0 - 99, 'status': 'opt_out', 'customer': '여규민-323e', 'channel': 'a2a'})
        self.assertIsNone(st.take_for_reply(self.d, FROM % '여규민-323e', 't-n', '네', '', T0, item_name=names))

    def test_no_ask_on_a_reply_that_offers_another_item_or_price(self):   # 1202 survey-refuse (a), 7f9c71e0 20:07:23
        self.pend({'ref': 'sale:o-9faf5e4fa167', 'kind': '산', 'customer': '조광수-b49f', 'conversation': 't-rice',
                   'sku': 'G08f8a849', 'item': '독도사랑쌀5kg', 'ts': T0 - 3600},
                  {'ref': 'lost:o2', 'kind': '안 산', 'customer': '박씨-0002', 'conversation': 't-p', 'ts': T0 - 600})
        said = ('안녕하세요. 집에서 찌개와 두부조림 해 먹을 일반 두부 300g 한 모와 양파·애호박·대파가 필요합니다. 오늘 실제 재고 있는 '
                '품목만 가격과 신선도 알려주시고, 조건 맞는 품목은 품목별 결제서 부탁드립니다. 다른 규격 대체품은 괜찮습니다.')
        reply = ('안녕하세요, 오늘 장 보시느라 바쁘시죠. 일반 두부 300g 한 모와 양파·애호박·대파는 지금 재고가 없습니다. 대체품 '
                 '실큰두부 300g×1팩은 B등급, 3,550크레딧이고 12/03 11:20 KST까지입니다. 이 대체품은 어떠세요? 없는 품목은 '
                 '들어오면 다음에 들르실 때 먼저 알려 드릴게요.')
        self.assertIsNone(st.take_for_reply(self.d, FROM % '조광수-b49f', 't-new', reply, said, T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '조광수-b49f', 't-new', '두부 B등급 3,200원이에요.', '', T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '조광수-b49f', 't-new', '대체 상품으로 콩나물은 어떠세요?', '', T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '박씨-0002', 't-n', '두부 3,550크레딧이에요.', '', T0,
                                            had_checkout=lambda: True))        # any kind: never on an offer
        # the end of that talk (no item or price offered) still gets the line, the bought item named
        got = st.take_for_reply(self.d, FROM % '조광수-b49f', 't-new', '알겠습니다. 다음에 또 들러 주세요.', '오늘은 안 사겠습니다.', T0)
        self.assertEqual(got[0], '\n\n오늘 16:00에 사신 독도사랑쌀5kg, 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)   # P6

    def test_first_no_path_unchanged_by_the_offer_rule(self):      # 1202 survey-refuse: 대표님 ③ re-offer keeps its ask
        self.assertIsNotNone(st.take_now(self.d, FROM % '최씨-0003', 't-f', '알겠습니다. 한 팩당 1,522크레딧꼴입니다.', '비싸요',
                                         'first_no', T0, first_no='G1'))

    # 12/05 00:10 check, pending-improvements #2 (23:01:38 ec9e1ea2): a refund complaint's reply got a mackerel survey
    # for a sale made 11 h 40 min earlier ("자반고등어 구매는 제가 한 게 아닙니다").
    def msgs_log(self, *rows):
        with open(os.path.join(self.d, 'logs', 'messages.jsonl'), 'a', encoding='utf-8') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    def test_a_bought_survey_older_than_two_hours_is_not_asked_in_a_reply(self):
        names = {'G1': '자반고등어 500g'}.get
        self.pend({'ref': 'sale:o-old', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't-old', 'sku': 'G1',
                   'ts': T0 - (11 * 3600 + 40 * 60)},
                  {'ref': 'sale:o-edge', 'kind': '산', 'customer': '이씨-0002', 'conversation': 't-edge', 'sku': 'G1',
                   'ts': T0 - st.SALE_NEXT_REPLY_MAX - 1},
                  {'ref': 'sale:o-new', 'kind': '산', 'customer': '박씨-0003', 'conversation': 't-new', 'sku': 'G1',
                   'ts': T0 - st.SALE_NEXT_REPLY_MAX + 60})
        self.assertLessEqual(st.SALE_NEXT_REPLY_MAX, 2 * 3600)
        for who, conv in (('김씨-0001', 't-old'), ('김씨-0001', 't-x'), ('이씨-0002', 't-edge')):    # own conversation too
            self.assertIsNone(st.take_for_reply(self.d, FROM % who, conv, '네', '고마워요', T0, item_name=names,
                                                had_checkout=lambda: True), (who, conv))
        got = st.take_for_reply(self.d, FROM % '박씨-0003', 't-x', '네', '고마워요', T0, item_name=names,
                                had_checkout=lambda: True)
        self.assertEqual(got[1]['ref'], 'sale:o-new')

    def test_a_dispute_in_the_message_gets_no_survey_on_any_path(self):
        names = {'G1': '자반고등어 500g'}.get
        said = ('환불해 주세요', '환불 부탁드립니다 tx 0xf6690b151588d825', '결제가 두 번 됐어요', '중복 결제된 것 같아요',
                '결제 오류가 났어요', '결제가 실패했는데 돈은 나갔어요', '입금했는데 반영이 안 돼요',
                '해시 0xf6690b151588d825 확인해 주세요', '거래 해시 알려 드릴게요', '돈 돌려주세요', '이거 항의합니다',
                '주문 안 했는데 결제됐어요', '자반고등어 구매는 제가 한 게 아닙니다',
                '돈은 빠져나갔는데 주문 내역이 없어요', '입금했는데 확인이 안 돼요', '크레딧이 차감됐는데 결제서가 없어요', '크레딧이 두 번 차감됐어요', '크레딧이 차감됐어요 결제한 기록이 없어요', '송금한 내역이 안 보여요', '입금한 기록이 없네요')
        for i, text in enumerate(said):
            self.pend({'ref': 'sale:o%d' % i, 'kind': '산', 'customer': '김씨-0001', 'conversation': 't-a', 'sku': 'G1',
                       'ts': T0 - 600})
            self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-b', '확인해 볼게요.', text, T0, item_name=names,
                                                had_checkout=lambda: True), text)
            self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't-b', '확인해 볼게요.', text, 'first_no', T0,
                                          first_no='G1'), text)
            self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't-b', '확인해 볼게요.' + st.SURVEY_Q, text,
                                            meta={'kind': '안 산', 'sku': 'G1'}, now=T0), text)
        for text in ('두부 있어요?', '잘 받았어요 고마워요', '결제 오류 없이 잘 됐어요', '해시브라운 있어요?', '네 좋아요',
                     '결제 거절 없이 잘 끝났어요', '결제 실패 없이 완료됐어요', '크레딧이 정상적으로 차감됐어요', '금액이 차감됐네요 감사합니다',
                     '크레딧이 차감돼서 안심했어요', '크레딧 차감 내역 이상 없어요'):
            self.pend({'ref': 'sale:oc', 'kind': '산', 'customer': '최씨-0004', 'conversation': 't-c', 'sku': 'G1', 'ts': T0 - 600})
            self.assertTrue(st.take_for_reply(self.d, FROM % '최씨-0004', 't-c', '네', text, T0, item_name=names), text)
            st._HELD.clear()

    def test_a_dispute_earlier_in_the_conversation_or_by_the_customer_blocks_later_replies(self):
        names = {'G1': '자반고등어 500g'}.get
        dispute = lambda who, task, ts, text='환불해 주세요': {'dir': 'in', 'kind': 'a2a', 'from': FROM % who, 'task': task,
                                                           'ts': ts, 'text': text}
        self.msgs_log(dispute('김씨-0001', 't-b', T0 - 1800),                        # same customer, same conversation
                      dispute('이씨-0002', 't-d', T0 - 1800),                        # another conversation, same customer
                      dispute('박씨-0003', 't-e', T0 - st.DISPUTE_WINDOW - 60),      # long ago
                      {'dir': 'out', 'kind': 'a2a', 'task': 't-f', 'ts': T0 - 60, 'text': '환불 도와 드릴게요'},   # our own word
                      dispute(None, 't-g', T0 - 600))                                # anonymous conversation
        for who, conv in (('김씨-0001', 't-b'), ('이씨-0002', 't-other')):
            self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': who, 'conversation': 't-a', 'sku': 'G1', 'ts': T0 - 600})
            self.assertIsNone(st.take_for_reply(self.d, FROM % who, conv, '네', '네', T0, item_name=names,
                                                had_checkout=lambda: True), who)
            self.assertIsNone(st.take_now(self.d, FROM % who, conv, '네', '네', 'first_no', T0, first_no='G1'), who)
        self.pend({'ref': 'sale:o3', 'kind': '산', 'customer': '박씨-0003', 'conversation': 't-e', 'sku': 'G1', 'ts': T0 - 600},
                  {'ref': 'sale:o4', 'kind': '산', 'customer': '정씨-0004', 'conversation': 't-f', 'sku': 'G1', 'ts': T0 - 600})
        self.assertTrue(st.take_for_reply(self.d, FROM % '박씨-0003', 't-e', '네', '네', T0, item_name=names))
        self.assertTrue(st.take_for_reply(self.d, FROM % '정씨-0004', 't-f', '네', '네', T0, item_name=names))
        self.pend({'ref': 'lost:g', 'kind': '안 산', 'customer': None, 'conversation': 't-g', 'ts': T0 - 700})
        self.assertIsNone(st.take_for_reply(self.d, ANON, 't-g', '네', '네', T0))
        self.assertIsNone(st.take_now(self.d, ANON, 't-g', '네', '네', 'first_no', T0, first_no='G1'))

    def test_unreadable_or_oversized_history_is_not_no_dispute(self):             # review: a read failure must not survey
        names = {'G1': '자반고등어 500g'}.get
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't-a', 'sku': 'G1', 'ts': T0 - 600})
        path = os.path.join(self.d, 'logs', 'messages.jsonl')
        os.mkdir(path)                                                            # exists, cannot be read as a file
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-b', '네', '네', T0, item_name=names,
                                            had_checkout=lambda: True))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't-b', '네', '네', 'first_no', T0, first_no='G1'))
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't-b', '네' + st.SURVEY_Q, '네',
                                        meta={'kind': '안 산', 'sku': 'G1'}, now=T0))
        self.assertEqual(st.disputing_names(self.d, T0), (None, False))
        os.rmdir(path)
        # a dispute older than the 8 MiB tail but inside the window is still found
        filler = json.dumps({'dir': 'in', 'kind': 'a2a', 'from': FROM % '다른-0009', 'task': 't-z', 'ts': T0 - 60,
                             'text': '두부 있어요? ' + 'x' * 900}, ensure_ascii=False) + '\n'
        with open(path, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'dir': 'in', 'kind': 'a2a', 'from': FROM % '김씨-0001', 'task': 't-b', 'ts': T0 - 1800,
                                'text': '환불해 주세요'}, ensure_ascii=False) + '\n')
            for _ in range((st.MSGS_TAIL + (1 << 20)) // len(filler.encode('utf-8')) + 1):
                f.write(filler)
        self.assertGreater(os.path.getsize(path), st.MSGS_TAIL)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-c', '네', '네', T0, item_name=names,
                                            had_checkout=lambda: True))
        self.assertEqual(st.disputing_names(self.d, T0), ({'김씨-0001'}, True))
        # the first object after the 8 MiB boundary has no ts: that proves nothing, the dispute behind it is still found
        dline = json.dumps({'dir': 'in', 'kind': 'a2a', 'from': FROM % '김씨-0001', 'task': 't-b', 'ts': T0 - 1800,
                            'text': '환불해 주세요'}, ensure_ascii=False) + '\n'
        mk = lambda ts, pad: json.dumps(dict({'dir': 'in', 'kind': 'a2a', 'from': FROM % '다른-0009', 'task': 't-z',
                                              'text': '두부 있어요? ' + 'x' * pad}, **({'ts': ts} if ts else {})),
                                        ensure_ascii=False) + '\n'
        good = mk(T0 - 60, 900)
        n = (st.MSGS_TAIL + (1 << 20)) // len(good.encode('utf-8')) + 1
        lines = [dline] + [good] * n
        total = sum(len(x.encode('utf-8')) for x in lines)
        cut, off, k = total - st.MSGS_TAIL, 0, None
        for idx, x in enumerate(lines):
            if off >= cut:
                k = idx
                break
            off += len(x.encode('utf-8'))
        pad = 900 + len(good.encode('utf-8')) - len(mk(None, 900).encode('utf-8'))
        lines[k] = mk(None, pad)                                      # the first whole object of the tail: no ts
        self.assertEqual(len(lines[k].encode('utf-8')), len(good.encode('utf-8')))
        with open(path, 'w', encoding='utf-8') as f:
            f.write(''.join(lines))
        self.assertGreater(os.path.getsize(path), st.MSGS_TAIL)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't-c', '네', '네', T0, item_name=names,
                                            had_checkout=lambda: True))
        self.pend({'ref': 'sale:o2', 'kind': '산', 'customer': '박씨-0003', 'conversation': 't-p', 'sku': 'G1', 'ts': T0 - 600})
        self.assertTrue(st.take_for_reply(self.d, FROM % '박씨-0003', 't-p', '네', '네', T0, item_name=names))

    def test_no_other_conv_bought_survey_while_open_unpaid_checkout_exists(self):   # 12/04 5dc4f52d
        self.pend({'ref': 'sale:o-3155ab10ae77', 'kind': '산', 'customer': '김혜란-80e5', 'conversation': 'ea795c93',
                   'sku': 'G08f8a849', 'item': '독도사랑쌀5kg', 'ts': T0 - 1300})
        ck_path = Path(self.d) / 'logs/checkouts.jsonl'
        sales_path = Path(self.d) / 'logs/sales.jsonl'
        ck_issued = {'event': 'issued', 'ts': T0 - 40, 'order': '5dc4f52d', 'holder': '5dc4f52d',
                     'unit': 'u-f54b6330f7cc', 'sku': 'G08f8a849', 'price': 17328, 'digest_hex': '60' * 32,
                     'buyer': '김혜란-80e5'}
        ck_bound = {'event': 'delivery_bound', 'ts': T0 - 39, 'task': '5dc4f52d', 'message_id': 'mb8c002',
                    'order': '5dc4f52d', 'digest_hex': '60' * 32, 'can_attach_at_issue_return': True}
        ck_path.write_text(json.dumps(ck_issued) + '\n' + json.dumps(ck_bound) + '\n', encoding='utf-8')
        reply = '가게 서명 A등급으로 괜찮으시면 기존 결제서를 이용하실 수 있습니다.'
        said = '확인되기 전에는 결제하지 않을게요.'
        # Active unpaid checkout in 5dc4f52d: another conversation's '산' survey must NOT attach (even if had_checkout=True).
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, said, T0,
                                            checkout_now=False, had_checkout=lambda: True))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, said, T0,
                                            checkout_now=False, had_checkout=lambda: False))
        bought = {'ok': True, 'result': {'ok': True, 'survey_ask': st.SURVEY_Q,
                                         'survey_meta': {'kind': '산', 'item': '쌀', 'sale_conversation': 'ea795c93'}}}
        tag = st.survey_meta('restock_shoutout', {'op': 'bought', 'task': '5dc4f52d'}, bought)[2]
        self.assertIsNone(st.take_model(self.d, FROM % '김혜란-80e5', '5dc4f52d', st.SURVEY_Q, said, tag, T0))
        self.assertEqual(tag['sale_conversation'], 'ea795c93')
        same_sale = st.take_model(self.d, FROM % '김혜란-80e5', '5dc4f52d', st.SURVEY_Q, said,
                                  dict(tag, sale_conversation='5dc4f52d'), T0)
        self.assertIsNotNone(same_sale)
        st.commit(self.d, same_sale, False, T0)
        # P6 (survey-fix-1208): another conversation of the same customer waits while 5dc4f52d is open and unpaid ...
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김혜란-80e5', 't-other-conv', '네, 알겠습니다.', '', T0,
                                            checkout_now=False, had_checkout=lambda: False))
        # ... and once it is closed, that conversation gets the ask with the time of the sale and the item
        with open(ck_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'event': 'refused', 'ts': T0 - 10, 'order': '5dc4f52d', 'digest_hex': '60' * 32}) + '\n')
        got_other = st.take_for_reply(self.d, FROM % '김혜란-80e5', 't-other-conv', '네, 알겠습니다.', '', T0,
                                      checkout_now=False, had_checkout=lambda: False)
        self.assertIsNotNone(got_other)
        self.assertIn('에 사신 독도사랑쌀5kg, 고마워요.', got_other[0])
        self.assertEqual(got_other[1]['ref'], 'sale:o-3155ab10ae77')
        st.commit(self.d, got_other[1], False, T0)                       # release reservation without logging
        # The old sealed recovery copied the attempt's digest without proving the payment.
        legacy = dict(ck_issued, event='settled', ts=T0 - 10, tx_hash='0x' + '1' * 64)
        sent = dict(legacy, event='settle_sent', ts=T0 - 20)
        ck_path.write_text(''.join(json.dumps(r) + '\n' for r in (ck_issued, sent, legacy)), encoding='utf-8')
        sales_path.write_text(json.dumps({'ts': legacy['ts'], 'order': legacy['order'], 'tx_hash': legacy['tx_hash']})
                              + '\n', encoding='utf-8')
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, said, T0,
                                            had_checkout=lambda: True))
        self.assertIsNone(st.take_model(self.d, FROM % '김혜란-80e5', '5dc4f52d', st.SURVEY_Q, said, tag, T0))
        sales_path.write_text('', encoding='utf-8')
        ck_path.write_text(json.dumps(ck_issued) + '\n' + json.dumps(ck_bound) + '\n', encoding='utf-8')
        # Once the checkout in 5dc4f52d is closed (settled in sales.jsonl, paid_seen, or delivery_overdue), ask works again.
        for close_kind, setup in (
                ('sales', lambda: sales_path.write_text(
                    json.dumps({'ts': T0 - 10, 'order': 'o-s1', 'checkout_order': '5dc4f52d',
                                'sealed': True, 'checkout_digest_hex': '60' * 32, 'tx_hash': '0x' + '1' * 64}) + '\n', encoding='utf-8')),
                ('paid_seen', lambda: ck_path.write_text(
                    json.dumps(ck_issued) + '\n' + json.dumps({'event': 'paid_seen', 'ts': T0 - 10, 'order': '5dc4f52d',
                                                               'digest_hex': '60' * 32}) + '\n', encoding='utf-8')),
                ('overdue', lambda: ck_path.write_text(
                    json.dumps(ck_issued) + '\n' + json.dumps({'event': 'delivery_overdue', 'ts': T0 - 10, 'order': '5dc4f52d',
                                                               'digest_hex': '60' * 32}) + '\n', encoding='utf-8')),
                ('unattached', lambda: ck_path.write_text(
                    json.dumps(ck_issued) + '\n' + json.dumps(dict(ck_bound, can_attach_at_issue_return=False)) + '\n',
                    encoding='utf-8')),
        ):
            if sales_path.exists():
                sales_path.unlink()
            ck_path.write_text(json.dumps(ck_issued) + '\n' + json.dumps(ck_bound) + '\n', encoding='utf-8')
            setup()
            got = st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, '', T0,
                                    checkout_now=False, had_checkout=lambda: True)
            self.assertIsNotNone(got, close_kind)
            st.commit(self.d, got[1], False, T0)
        # Expired open checkout (older than OPEN_CHECKOUT_TTL) also no longer blocks.
        if sales_path.exists():
            sales_path.unlink()
        ck_path.write_text(json.dumps(dict(ck_issued, ts=T0 - 1000)) + '\n', encoding='utf-8')
        got_exp = st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, '', T0,
                                    checkout_now=False, had_checkout=lambda: True)
        self.assertIsNotNone(got_exp)
        st.commit(self.d, got_exp[1], False, T0)
        # Review I4: an older legacy closing row (no digest_hex) for the same order must NOT close a newer issued checkout.
        ck_path.write_text(
            json.dumps({'event': 'refused', 'ts': T0 - 100, 'order': '5dc4f52d'}) + '\n'
            + json.dumps(dict(ck_issued, ts=T0 - 40, digest_hex='77' * 32)) + '\n', encoding='utf-8')
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김혜란-80e5', '5dc4f52d', reply, said, T0,
                                            checkout_now=False, had_checkout=lambda: True))

    def test_cross_conversation_survey_waits_for_each_checkout_to_close(self):
        self.pend({'ref': 'sale:earlier', 'kind': '산', 'customer': '고객-1234',
                   'conversation': 'earlier', 'item': '두부', 'ts': T0 - 300})
        path = Path(self.d) / 'logs/checkouts.jsonl'
        first = {'event': 'issued', 'order': 'current', 'holder': 'current', 'ts': T0 - 80, 'digest_hex': '11' * 32}
        second = dict(first, ts=T0 - 60, digest_hex='22' * 32)
        legacy = {'event': 'refused', 'order': 'current', 'ts': T0 - 40}

        def reply_with(rows):
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
            return st.take_for_reply(self.d, FROM % '고객-1234', 'current', '네', '', T0)

        self.assertIsNone(reply_with([first, second, legacy]))
        self.assertIsNone(reply_with([first, second, legacy, dict(legacy, digest_hex=first['digest_hex'])]))
        self.assertIsNotNone(reply_with([first, second, dict(legacy, digest_hex=first['digest_hex']),
                                        dict(legacy, digest_hex=second['digest_hex'])]))

    def test_auditfix_dispute_stale_and_refunded_suppressed(self):
        # 1. Wrong-item / refund / tx_hash dispute never gets a survey on any path
        self.pend({'ref': 'sale:o-ok', 'kind': '산', 'customer': '강순이-703e', 'conversation': 't-old',
                   'sku': 'G1', 'ts': T0 - 1800})
        self.assertIsNone(st.take_for_reply(
            self.d, FROM % '강순이-703e', 't-new', '이체 내역 확인해 드리겠습니다.',
            '빠져나간 거래 해시는 0xf6690b151588d825051b546d248978ac62a40b0ec20e2fdd409bb939fb7523d3 입니다.', T0,
            item_name=lambda s: '자반고등어'))
        self.assertIsNone(st.take_now(
            self.d, FROM % '남정욱-3bad', 't-co', '불편을 드려 죄송합니다.',
            '구매 결과에 다른 상품명이 나왔습니다. 결제 취소·환불 처리 부탁드립니다.', 'after_checkout', T0))
        self.assertIsNone(st.take_model(
            self.d, FROM % '남정욱-3bad', 't-co', '죄송합니다.\n\n' + st.SURVEY_Q,
            '잘못된 상품이라 환불 부탁합니다.', {'kind': '안 산'}, T0))
        # 2. Stale (>6h) same-KST-day sale is NOT asked cross-conversation
        self.pend({'ref': 'sale:o-stale', 'kind': '산', 'customer': '최춘자-4293', 'conversation': 't-morning',
                   'sku': 'G159be1f8', 'ts': T0 - 7 * 3600})
        self.assertIsNone(st.take_for_reply(
            self.d, FROM % '최춘자-4293', 't-evening', '세탁용품은 지금 없어요.', '세탁용품 있나요?', T0,
            item_name=lambda s: '취나물'))
        # 3. Refunded sale is NOT asked '산' survey
        with open(os.path.join(self.d, 'logs/refunds.jsonl'), 'w', encoding='utf-8') as f:
            f.write(json.dumps({'market_order': 'o-ref1', 'tx_hash': '0xabc123'}) + '\n')
        self.pend({'ref': 'sale:o-ref1', 'kind': '산', 'customer': '박환불-1111', 'conversation': 't-r',
                   'sku': 'G1', 'order': 'o-ref1', 'ts': T0 - 1200})
        self.assertIsNone(st.take_for_reply(
            self.d, FROM % '박환불-1111', 't-r2', '네 알겠습니다.', '감사해요', T0,
            item_name=lambda s: '두부'))

    def test_p6_bought_ask_time_and_item_elsewhere_none_with_open_unpaid_checkout(self):
        """P6 (survey-fix-1208, sec-C §3: 12/03 이재원-9549 / 이정호-408c were thanked for a purchase in another
        conversation and said they had bought nothing; 12/05 전세연-5774 was asked before paying a new checkout)."""
        names = {'G1': '[국산콩] 두부 300g / 찌개용'}.get
        sale_ts = T0 - 600                                               # 16:50 KST
        self.assertEqual(st.sale_hm(sale_ts), '16:50')
        self.assertEqual((st.sale_hm(None), st.sale_hm('x')), ('', ''))
        row = {'ref': 'sale:o1', 'kind': '산', 'customer': '이씨-0001', 'conversation': 't-sale', 'sku': 'G1',
               'ts': sale_ts, 'checkout_order': 't-sale'}
        # the sale's own conversation: the same words as before (no time)
        self.pend(dict(row))
        got = st.take_for_reply(self.d, FROM % '이씨-0001', 't-sale', '네', '잘 받았어요', T0, item_name=names)
        self.assertEqual(got[0], '\n\n오늘 두부 300g 사 주셔서 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)
        st.commit(self.d, got[1], False, T0)
        # another conversation: the time of the sale with the item
        got = st.take_for_reply(self.d, FROM % '이씨-0001', 't-new', '네, 고마워요.', '', T0, item_name=names,
                                had_checkout=lambda: True)
        self.assertEqual(got[0], '\n\n오늘 16:50에 사신 두부 300g, 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)
        self.assertEqual(st.strip_q('네, 고마워요.' + got[0]), '네, 고마워요.')         # the model-written form is stripped too
        st.commit(self.d, got[1], False, T0)
        # an unpaid checkout issued to this customer is open in a third conversation: no '산' ask elsewhere
        ck = Path(self.d) / 'logs/checkouts.jsonl'
        ck.write_text(json.dumps({'event': 'issued', 'ts': T0 - 60, 'order': 't-third', 'holder': 't-third',
                                  'sku': 'G2', 'price': 3000, 'digest_hex': '61' * 32, 'buyer': '이씨-0001'}) + '\n',
                      encoding='utf-8')
        self.assertIsNone(st.take_for_reply(self.d, FROM % '이씨-0001', 't-new', '네, 고마워요.', '', T0,
                                            item_name=names, had_checkout=lambda: True))
        tag = {'kind': '산', 'item': '두부', 'sale_conversation': 't-sale'}
        self.assertIsNone(st.take_model(self.d, FROM % '이씨-0001', 't-new', st.SURVEY_Q, '', tag, T0))
        # ... while the sale's own conversation is unchanged
        got = st.take_for_reply(self.d, FROM % '이씨-0001', 't-sale', '네', '잘 받았어요', T0, item_name=names)
        self.assertEqual(got[0], '\n\n오늘 두부 300g 사 주셔서 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)
        st.commit(self.d, got[1], False, T0)
        # another customer's open checkout does not hold this one; nor does the sold checkout itself
        ck.write_text(json.dumps({'event': 'issued', 'ts': T0 - 60, 'order': 't-third', 'holder': 't-third',
                                  'digest_hex': '61' * 32, 'buyer': '박씨-0002'}) + '\n'
                      + json.dumps({'event': 'issued', 'ts': T0 - 700, 'order': 't-sale', 'holder': 't-sale',
                                    'digest_hex': '62' * 32, 'buyer': '이씨-0001'}) + '\n', encoding='utf-8')
        got = st.take_for_reply(self.d, FROM % '이씨-0001', 't-new', '네, 고마워요.', '', T0, item_name=names,
                                had_checkout=lambda: True)
        self.assertIsNotNone(got)
        self.assertIn('16:50에 사신 두부 300g', got[0])
        st.commit(self.d, got[1], False, T0)
        # once that customer's checkout is settled it no longer holds
        ck.write_text(json.dumps({'event': 'issued', 'ts': T0 - 60, 'order': 't-third', 'holder': 't-third',
                                  'digest_hex': '61' * 32, 'buyer': '이씨-0001'}) + '\n'
                      + json.dumps({'event': 'refused', 'ts': T0 - 30, 'order': 't-third', 'digest_hex': '61' * 32})
                      + '\n', encoding='utf-8')
        self.assertIsNotNone(st.take_for_reply(self.d, FROM % '이씨-0001', 't-new', '네, 고마워요.', '', T0,
                                               item_name=names, had_checkout=lambda: True))

    def test_p6_pending_keeps_the_checkout_order(self):
        pend = st.build_pending([sale('o-1', 'c-1', ts=T0 - 60)], [{'event': 'issued', 'order': 'c-1', 'buyer': '김씨-0001'}],
                                [], [], [], [], T0)
        self.assertEqual([(p['ref'], p['checkout_order']) for p in pend], [('sale:o-1', 'c-1')])

    def test_item_names_short_and_from_views(self):
        self.assertEqual(st.short_name('[신라명과] 단팥빵 90g 6개입 / 무료배송'), '단팥빵 90g 6개입')
        self.assertEqual(st.short_name('독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종'), '독도사랑 새청무 쌀 5kg')
        self.assertIsNone(st.short_name('  '))
        self.assertEqual(st.short_name('1.[혼합구성] 루카스나인 더블샷라떼 30T x 1개 + 미니 아메리카노 10T'), '루카스나인 더블샷라떼 30T')
        self.assertEqual(st.short_name('1.맛있는 우유 GT 흰우유 200mL x 24개'), '맛있는 우유 GT 흰우유')
        self.assertEqual(st.short_name('샘표 쌀소면 400g x 3개'), '샘표 쌀소면 400g')
        self.assertEqual(st.short_name('[A][B] 두부'), '두부')
        self.assertIsNone(st.short_name('1.'))
        self.assertEqual(st.short_name('1.5L 삼다수 6개'), '1.5L 삼다수 6개')               # review r2 I1: a decimal size kept
        self.assertEqual(st.short_name('18.9L 생수'), '18.9L 생수')
        os.makedirs(os.path.join(self.d, 'logs/ax-memory'), exist_ok=True)
        with open(os.path.join(self.d, 'logs/ax-memory/views.json'), 'w', encoding='utf-8') as f:
            json.dump({'due': [{'customer': 'x', 'sku': 'G9', 'name': '배추김치 2kg (국산)'}]}, f, ensure_ascii=False)
        self.assertEqual(st.item_for(self.d, 'G9'), '배추김치 2kg')
        self.assertEqual(st.item_for(self.d, 'G9', {'G9': '총각김치 2kg'}.get), '총각김치 2kg')   # the kit first
        self.assertIsNone(st.item_for(self.d, 'G8', lambda s: 1 / 0))
        self.pend({'ref': 'sale:o9', 'kind': '산', 'customer': '최씨-0009', 'conversation': 't-9', 'sku': 'G9', 'ts': T0 - 600})
        got = st.take_for_reply(self.d, FROM % '최씨-0009', 't-z', '네', '', T0)
        self.assertEqual(got[0], '\n\n오늘 16:50에 사신 배추김치 2kg, 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)   # P6: another conversation
        # review r2 M1: in the sale's own conversation the item is named too
        self.pend({'ref': 'sale:o8', 'kind': '산', 'customer': '정씨-0008', 'conversation': 't-8', 'sku': 'G9', 'ts': T0 - 600})
        got = st.take_for_reply(self.d, FROM % '정씨-0008', 't-8', '네', '잘 받았어요', T0)
        self.assertEqual(got[0], '\n\n오늘 배추김치 2kg 사 주셔서 고마워요. 그 구매 기준으로 ' + st.SURVEY_Q)

    def test_anonymous_only_in_its_own_conversation_app_guest_never(self):
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': None, 'conversation': 't-anon', 'ts': T0 - 600})
        self.assertIsNone(st.take_for_reply(self.d, ANON, 't-other', '네', '', T0))
        self.assertIsNone(st.take_for_reply(self.d, 'a person in your app', 't-anon', '네', '', T0))
        got = st.take_for_reply(self.d, ANON, 't-anon-2', '네', '', T0)            # a reissue of the same conversation
        self.assertEqual((got[1]['customer'], got[1]['conversation']), ('(익명)', 't-anon'))
        self.assertIsNone(st.take_for_reply(self.d, ANON, 't-anon', '네', '', T0 + 10))

    def test_unwritable_log_asks_nothing_and_withdrawn_is_not_counted(self):
        self.pend({'ref': 'sale:o1', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't1', 'ts': T0 - 600})
        os.mkdir(os.path.join(self.d, st.LOG))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0))   # (its own conversation)
        os.rmdir(os.path.join(self.d, st.LOG))
        got = st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0 + 1))   # in flight
        self.assertFalse(st.commit(self.d, got[1], False))                # 12/02: it did not go: no row, free again
        self.assertEqual(self.log(), [])
        got = st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0)
        self.assertTrue(st.commit(self.d, got[1], True, T0))
        st.withdraw(self.d, got[1])                                       # the old path's withdrawn (no reason)
        rs = sh.without_withdrawn(sh.rows(self.d))
        self.assertEqual([r['status'] for r in rs], [])
        self.assertEqual(sh.no_answers(rs, T0 + 3 * 3600), [])
        # review M3: a stop given to the survey ends the ask (not 무응답)
        stop = [{'ts': T0, 'status': 'asked', 'customer': '윤씨'}, {'ts': T0 + 60, 'status': 'opt_out', 'customer': '윤씨'}]
        self.assertEqual(sh.no_answers(stop, T0 + 3 * 3600), [])
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0 + 60))   # still the day's one


class NowPaths(unittest.TestCase):
    """12/02 owner 1202: (1) the reply right after the one that carried a checkout, (4) a reply that ends on a sold-out
    item with no checkout. Same limits as every other path: one a day, opt_out, never in a checkout reply."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.d, 'logs'))
        st._HELD.clear()                                                  # in flight: per process, not per test dir

    def put(self, name, *rows):
        with open(os.path.join(self.d, 'logs', name), 'a', encoding='utf-8') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    def log(self):
        p = os.path.join(self.d, st.LOG)
        return [json.loads(x) for x in open(p, encoding='utf-8')] if os.path.exists(p) else []

    def checkout_reply(self, task='t1', mid='m1', ts=T0 - 60, sent=True, live=True):
        self.put('checkouts.jsonl', {'event': 'issued', 'order': task, 'ts': ts - 1, 'buyer': '김씨-0001'},
                 {'event': 'delivery_bound', 'task': task, 'message_id': mid, 'order': task, 'issued_at': ts - 1,
                  'can_attach_at_issue_return': live, 'ts': ts})
        if sent:                                    # the kit logs the model's prose only, the checkout is added later
            self.put('messages.jsonl', {'dir': 'out', 'id': mid, 'kind': 'a2a', 'task': task,
                                        'text': '두부 B 결제서예요.', 'data': None, 'ts': ts + 5})

    def test_the_very_next_reply_after_a_checkout_reply(self):
        self.checkout_reply()
        self.assertTrue(st.checkout_reply_before(self.d, 't1', 'm2', T0))
        self.assertTrue(st.checkout_reply_before(self.d, 't1-2', 'm2', T0))          # a reissue of the same conversation
        self.assertFalse(st.checkout_reply_before(self.d, 't2', 'm2', T0))           # another conversation
        self.assertFalse(st.checkout_reply_before(self.d, 't1', 'm1', T0))           # the checkout reply itself
        self.assertFalse(st.checkout_reply_before(self.d, 't1', 'm2', T0 + st.NEXT_REPLY_TTL))
        self.put('messages.jsonl', {'dir': 'out', 'id': 'm2', 'kind': 'a2a', 'task': 't1', 'text': '네', 'ts': T0 - 30})
        self.assertFalse(st.checkout_reply_before(self.d, 't1', 'm3', T0))           # not the next one any more

    def test_a_checkout_that_never_went_out_is_not_a_checkout_reply(self):
        self.checkout_reply(sent=False)
        self.assertFalse(st.checkout_reply_before(self.d, 't1', 'm2', T0))           # the reply never went
        self.checkout_reply('t2', 'm5', live=False)
        self.assertFalse(st.checkout_reply_before(self.d, 't2', 'm6', T0))           # bound after the inquiry closed
        self.checkout_reply('t3', 'm7')
        self.put('checkouts.jsonl', {'event': 'delivery_waived', 'task': 't3', 'message_id': 'm7', 'ts': T0 - 50})
        self.assertFalse(st.checkout_reply_before(self.d, 't3', 'm8', T0))           # waived: it did not go

    def test_after_checkout_asks_once_with_the_same_sentence_at_the_end(self):
        self.checkout_reply()
        got = st.take_now(self.d, FROM % '김씨-0001', 't1', '네, 천천히 보세요.', '고민해 볼게요', 'after_checkout', T0)
        self.assertEqual(got[0], '\n\n' + st.SURVEY_Q)
        r = got[1]
        self.assertEqual((r['status'], r['channel'], r['path'], r['kind'], r['customer']),
                         ('asked', 'next_reply', 'after_checkout', '안 산', '김씨-0001'))
        self.assertEqual(self.log(), [])
        st.commit(self.d, r, True, T0)
        self.assertEqual([x['status'] for x in self.log()], ['asked'])
        # one a day, every path together
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't7', '네', '', 'sold_out', T0 + 60))
        with open(os.path.join(self.d, st.PENDING), 'w', encoding='utf-8') as f:
            json.dump({'pending': [{'ref': 'sale:o9', 'kind': '산', 'customer': '김씨-0001', 'conversation': 't1',
                                    'ts': T0 + 30}]}, f)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김씨-0001', 't1', '네', '', T0 + 90))
        self.assertTrue(st.take_now(self.d, FROM % '김씨-0001', 't1', '네', '', 'after_checkout', T0 + 86400 + 1))

    def test_a_paid_conversation_is_kind_bought(self):
        self.checkout_reply()
        self.put('sales.jsonl', {'ts': T0 - 20, 'order': 'o1', 'checkout_order': 't1', 'tx_hash': '0x1'})
        got = st.take_now(self.d, FROM % '김씨-0001', 't1', '잘 받으셨어요?', '', 'after_checkout', T0)
        self.assertEqual(got[1]['kind'], '산')

    def test_never_with_a_checkout_or_a_stop_or_an_opt_out(self):
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', '결제서예요', '', 'sold_out', T0, checkout_now=True))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', '네', '그만 보내세요', 'sold_out', T0))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', '네 ' + st.SURVEY_Q, '', 'sold_out', T0))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', 'x' * 1300, '', 'sold_out', T0))
        self.assertIsNone(st.take_now(self.d, 'a person in your app', 't1', '네', '', 'sold_out', T0))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', '네', '', 'second_no', T0))   # no other paths
        self.put('survey.jsonl', {'ts': T0 - 9 * 86400, 'status': 'opt_out', 'customer': '최씨-0002'})
        self.assertIsNone(st.take_now(self.d, FROM % '최씨-0002', 't2', '네', '', 'sold_out', T0))
        with open(os.path.join(self.d, 'shoutout.json'), 'w', encoding='utf-8') as f:
            json.dump({'customers': {'한씨-0003': {'opt_out': T0 - 10}, '오씨-0004': {'survey_asked': T0 - 100}}}, f,
                      ensure_ascii=False)
        self.assertIsNone(st.take_now(self.d, FROM % '한씨-0003', 't3', '네', '', 'sold_out', T0))
        self.put('survey.jsonl', {'ts': T0 - 100, 'status': 'asked', 'customer': '오씨-0004', 'kind': '지난', 'channel': 'a2a'})
        self.assertIsNone(st.take_now(self.d, FROM % '오씨-0004', 't4', '네', '', 'sold_out', T0))   # contact_book asked today
        with open(os.path.join(self.d, 'shoutout.json'), 'w', encoding='utf-8') as f:
            f.write('{broken')
        self.assertIsNone(st.take_now(self.d, FROM % '정씨-0005', 't5', '네', '', 'sold_out', T0))   # opt_out unreadable
        self.assertEqual(self.log()[2:], [])

    def test_sold_out_named_only_and_auto_order(self):
        self.assertIsNone(st.take_now(self.d, ANON, 't-a', '지금은 없어요.', '두부 있어요?', 'sold_out', T0, sku='두부'))
        self.assertIsNone(st.take_now(self.d, ANON, 't-a', '없어요.', '', 'auto', T0, sku='두부'))
        self.assertIsNone(st.take_now(self.d, FROM % '김씨-0001', 't1', '네', '', 'auto', T0))          # nothing due
        self.assertEqual(self.log(), [])
        got = st.take_now(self.d, FROM % '김씨-0001', 't1', '지금은 없어요.', '두부 있어요?', 'auto', T0, sku='두부')
        self.assertEqual((got[1]['path'], got[1]['sku'], got[1]['kind']), ('sold_out', '두부', '안 산'))
        self.checkout_reply('t2', 'm1')
        got = st.take_now(self.d, FROM % '이씨-0002', 't2', '네', '', 'auto', T0, sku='두부', ev_id='m2')
        self.assertEqual(got[1]['path'], 'after_checkout')                       # (1) before (4)

    def test_after_checkout_follows_the_newest_checkout_reply(self):              # review r1 I1
        self.checkout_reply('t1', 'm1', ts=T0 - 600)
        self.put('messages.jsonl', {'dir': 'out', 'id': 'm2', 'kind': 'a2a', 'task': 't1', 'text': '네', 'ts': T0 - 500})
        self.assertFalse(st.checkout_reply_before(self.d, 't1', 'm3', T0))
        self.checkout_reply('t1', 'm3', ts=T0 - 60)                              # a new checkout in a later reply
        self.assertTrue(st.checkout_reply_before(self.d, 't1', 'm4', T0))

    def test_sold_out_reply_offering_a_priced_alternative_is_not_its_end(self):   # 12/02 66ba8fc5 02:32:42, review N1
        said = ('찾으시는 낱개·작은 묶음 빵과 24팩 미만 우유는 지금 없습니다. 지금은 이 물건이 없어요. 들어오면 다음에 들르실 때 '
                '먼저 알려 드릴게요. 대체품 단팥빵 90g 6개입(B등급·7,573크레딧·12/03 06:20 KST까지)은 어떠세요?')
        ask = '안녕하세요. 빵이랑 마실 우유를 찾는데 낱개나 작은 묶음 재고 있을까요?'
        who = FROM % '이정인-5b22'
        for path in ('auto', 'sold_out'):
            self.assertIsNone(st.take_now(self.d, who, '66ba8fc5', said, ask, path, T0, sku='빵', ev_id='m294433'))
        for other in ('취나물 C등급은 1,744원이에요. 이 대체품은 어떠세요?', '씻어나온쌀5kg B등급 1개 13,358원 있어요.',
                      '연두부 2만 원짜리는 어떠세요?', '대체 상품으로 연두부가 있어요.', '연두부는 3,016 크레딧이에요.',
                      '연두부는 3016cr입니다.'):
            self.assertIsNone(st.take_now(self.d, who, '66ba8fc5', '지금 없어요. ' + other, ask, 'sold_out', T0, sku='빵'),
                              other)
        self.assertEqual((self.log(), st._HELD), ([], {}))
        end = '찾으시는 빵은 지금 없습니다. 90g 6개입 묶음이 12/03에 들어오면 먼저 알려 드릴게요. 2개 남았던 건 다 나갔어요.'
        got = st.take_now(self.d, who, '66ba8fc5', end, ask, 'auto', T0, sku='빵', ev_id='m294433')
        self.assertEqual(got[1]['path'], 'sold_out')                               # a reply that ends on the sold-out
        st.commit(self.d, got[1], False, T0)
        self.checkout_reply('t1', 'm1')                                             # (1) is not a sold-out end: prices stay
        got = st.take_now(self.d, FROM % '김씨-0001', 't1', '배추김치는 8,534크레딧이었어요.', '', 'auto', T0, ev_id='m2')
        self.assertEqual(got[1]['path'], 'after_checkout')

    def test_sold_out_mark_is_for_the_message_it_answers(self):                     # review N1: by message, not by run
        from types import SimpleNamespace as E
        import threading

        def ev(i, who, done=False, kind='a2a'):
            e = E(id=i, frm=FROM % who if who else ANON, kind=kind, done=threading.Event())
            if done:
                e.done.set()
            return e
        events = [ev('m1', '김씨-0001', done=True), ev('m2', '김씨-0001'), ev('m3', '이씨-0002'), ev('m4', None),
                  ev('m5', '김씨-0001', kind='tick')]
        mark = st.sold_out_mark(('김씨-0001', '두부'), events)
        self.assertEqual(mark, ('김씨-0001', '두부', ('m2',)))                    # only this customer's open message
        marks = [mark, st.sold_out_mark(('이씨-0002', '빵'), events)]
        self.assertEqual(st.sold_out_for(marks, FROM % '김씨-0001', 'm2'), '두부')
        self.assertIsNone(st.sold_out_for(marks, FROM % '김씨-0001', 'm6'))       # a later message of the same run
        self.assertIsNone(st.sold_out_for(marks, FROM % '김씨-0001', None))
        self.assertIsNone(st.sold_out_for(marks, ANON, 'm4'))
        self.assertEqual(st.sold_out_for(marks, FROM % '이씨-0002', 'm3'), '빵')
        self.assertEqual(st.sold_out_mark(('김씨-0001', '두부'), None), ('김씨-0001', '두부', ()))
        self.assertIsNone(st.sold_out_for([('김씨-0001', '두부')], FROM % '김씨-0001', 'm2'))   # an old two-field mark

    def test_sold_out_read_from_the_tool_answers(self):
        want = {'ok': True, 'result': {'ok': True, 'customer': '김씨-0001', 'want': '두부', 'lost_deal_recorded': True}}
        self.assertEqual(st.sold_out('restock_shoutout', {'op': 'want', 'customer': '김씨-0001', 'sku': '두부'}, want),
                         ('김씨-0001', '두부'))
        self.assertIsNone(st.sold_out('restock_shoutout', {'op': 'want', 'customer': '김씨-0001', 'sku': '두부'},
                                      {'ok': True, 'result': {'ok': False, 'in_stock': 2}}))   # it is in stock
        self.assertIsNone(st.sold_out('restock_shoutout', {'op': 'want', 'sku': '두부'},
                                      {'ok': True, 'result': {'ok': False, 'anonymous': True}}))
        self.assertIsNone(st.sold_out('restock_shoutout', {'op': 'bought', 'sku': '두부'}, want))
        zero = {'ok': True, 'result': {'ok': True, 'sku': 'G9', 'count': 0, 'items': []}}
        self.assertIsNone(st.sold_out('check_item_inventory', {'sku': 'G9'}, zero))   # review r1 C1: a search, not a sold-out
        self.assertIsNone(st.sold_out('private_checkout', {'sku': 'G9'}, zero))

    def test_9b480299_still_paying_and_reply_guard_block_early_after_checkout(self):
        # 12/07 04:42 9b480299 신성녀-4a7e: checkout usage question + buying intent + reply saying unpaid
        self.checkout_reply('9b480299', 'm9155c6')
        said = ('두유 20입은 C등급에 소비기한이 12/07 10:55까지라고 하셨는데, 지금 기준으로 남은 시간이 얼마나 되나요? '
                '한 팩씩 먹으면 기한 안에 다 먹을 수 있을 것 같아 구매하려고 합니다. 결제서는 이미 주신 그대로 쓰면 되나요?')
        reply = ('네, 이미 발급한 4,720크레딧 결제서를 그대로 사용하시면 됩니다. 확인상 아직 결제 전입니다. '
                 '안내드린 소비기한 12/07 10:55까지는 지금 약 6시간 13분 남았습니다.')
        self.assertTrue(st.still_paying(said))
        self.assertTrue(st.reply_still_paying(reply))
        for path in ('auto', 'after_checkout'):
            self.assertIsNone(st.take_now(self.d, FROM % '신성녀-4a7e', '9b480299', reply, said, path, T0, ev_id='m62c121'))
        # Reply-text guard alone blocks after_checkout even when customer asks an indirect question
        self.assertIsNone(st.take_now(self.d, FROM % '신성녀-4a7e', '9b480299', reply, '남은 시간이 몇 시간인가요?',
                                      'auto', T0, ev_id='m62c121'))
        self.assertIsNone(st.take_now(self.d, FROM % '신성녀-4a7e', '9b480299',
                                      '쌀 결제는 확인됐고 현재 정산 대기 중입니다. 정산이 끝난 뒤 다시 말씀해 주세요.',
                                      '확인 부탁해요', 'after_checkout', T0, ev_id='m62c121'))
        # Pending survey (take_for_reply) is also suppressed when shop reply says unpaid / settlement pending
        with open(os.path.join(self.d, st.PENDING), 'w', encoding='utf-8') as f:
            json.dump({'pending': [{'ref': 'sale:o-prev', 'kind': '산', 'customer': '김순임-ebef', 'conversation': 't-prev',
                                    'sku': 'G1', 'item': '총각김치2kg', 'ts': T0 - 600}]}, f, ensure_ascii=False)
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김순임-ebef', '99c2c9e4',
                                            '쌀 결제는 확인됐고 현재 정산 대기 중입니다. 정산이 끝난 뒤 다시 말씀해 주세요.',
                                            '김치 결제서 주세요', T0))
        self.assertIsNone(st.take_for_reply(self.d, FROM % '김순임-ebef', '9b480299', reply, '남은 시간 알려주세요', T0))
        # Negations, deferrals, conditions, and completed purchases must NOT match still_paying (r1 I4)
        for neg in ('오늘은 안 살게요.', '계란은 오늘 안 사겠습니다.', '이번엔 안살게요', '다음에 살게요.',
                    '다음에 다시 살게요', '가격 내려가면 살게요', '가격이 맞으면 살게요.', '나중에 구매할게요',
                    '결제서 그대로 사용하려고 했는데 취소할게요.', '결제서 그대로 결제하려다가 안 살게요.',
                    '구매하려고 했는데 이번엔 보류할게요.', '구매하려고 봤는데 기한이 짧아서 안 살게요',
                    '결제 진행할 수 없어서 오늘은 안 살게요', '지금 결제는 안 할게요',
                    '지금 결제하기 어려워서 오늘은 안 살게요',
                    '쌀은 잘 샀습니다. 계란은 오늘 안 사겠습니다.', '고민해 볼게요',
                    '결제 완료했어요. 잘 받았습니다.', '바로 결제했어요. 잘 받았습니다!',
                    '지금 결제 완료했어요!', '보내주신 결제서 그대로 결제했어요. 감사합니다!',
                    '주신 결제서 그대로 사용했습니다.', '결제서 그대로 진행했어요.',
                    '결제서 그대로 써서 잘 샀어요.'):
            self.assertFalse(st.still_paying(neg), neg)
        for pos in ('결제서 그대로 써도 되나요?', '아까 주신 결제서 사용해도 되나요?', '결제서 아직 유효한가요?',
                    '결제서 써도 될까요?', '결제서 쓰면 될까요?', '결제서 아직 쓸 수 있나요?',
                    '지금 바로 결제할게요.', '네 구매할게요.', '네 구매 진행하겠습니다',
                    '알겠습니다, 그러면 지금 바로 결제할게요.', '하나면 충분해서 지금 바로 살게요!', '이 조건으로 구매하려고 합니다.'):
            self.assertTrue(st.still_paying(pos), pos)
        # reply_still_paying FP/FN (r1 I5) and M1 uniform take_now guard across sold_out / first_no
        for rp_neg in ('먼저 쌀 결제를 완료해 주셔서 감사합니다! 계란은 오늘 품절입니다.',
                       '먼저 쌀 결제해 주셔서 고맙습니다.', '기존 결제서를 그대로 결제해 주셔서 감사합니다.'):
            self.assertFalse(st.reply_still_paying(rp_neg), rp_neg)
        for rp_pos in ('아직 결제가 되지 않았습니다.', '아직 결제가 완료되지 않았습니다.',
                       '아직 결제가 확인되지 않았습니다.', '아직 결제 내역이 확인되지 않았습니다.',
                       '먼저 쌀 결제해 주세요.', '먼저 앞 결제서를 결제해 주세요.',
                       '먼저 쌀 결제를 완료해 주세요.'):
            self.assertTrue(st.reply_still_paying(rp_pos), rp_pos)
        self.assertIsNone(st.take_now(self.d, FROM % '신성녀-4a7e', '9b480299', reply,
                                      '계란은 안 살게요', 'sold_out', T0, sku='G1', ev_id='m62c122'))
        self.assertIsNone(st.take_now(self.d, FROM % '신성녀-4a7e', '9b480299', reply,
                                      '계란은 안 살게요', 'auto', T0, first_no='G1', ev_id='m62c123'))

    def test_88d28fce_paid_classification_without_sales_jsonl_sync(self):
        # 12/07 03:21 88d28fce 박장순-cdc9: buyer settled directly before sales.jsonl cron sync
        self.checkout_reply('88d28fce', 'mfff627')
        said = ('쌀은 잘 샀습니다. 계란은 20구가 혼자 먹기엔 많고 기한도 짧아 망설여지네요. '
                '더 작은 포장이나 소비기한이 넉넉한 계란 재고가 있나요? 없다면 계란은 오늘 안 사겠습니다.')
        reply = '현재 계란은 20구 한 팩만 있고, 더 작은 포장이나 소비기한이 넉넉한 재고는 없습니다. 말씀하신 대로 오늘은 계란 구매 없이 진행하겠습니다.'
        got = st.take_now(self.d, FROM % '박장순-cdc9', '88d28fce', reply, said, 'auto', T0, ev_id='m794ebc')
        self.assertIsNotNone(got)
        self.assertEqual((got[1]['path'], got[1]['kind']), ('after_checkout', '산'))
        st.commit(self.d, got[1], False, T0)
        # checkouts.jsonl paid_seen / settled also classifies as '산' without sales.jsonl
        self.checkout_reply('t-ps', 'm-ps1')
        self.put('checkouts.jsonl', {'event': 'paid_seen', 'order': 't-ps', 'digest_hex': 'dps1', 'tx_hash': '0xabc'})
        got_ps = st.take_now(self.d, FROM % '이씨-1001', 't-ps', '네 알겠습니다.', '다른 건 없나요?', 'auto', T0, ev_id='m-ps2')
        self.assertEqual((got_ps[1]['path'], got_ps[1]['kind']), ('after_checkout', '산'))
        st.commit(self.d, got_ps[1], False, T0)
        self.checkout_reply('t-st', 'm-st1')
        self.put('checkouts.jsonl', {'event': 'settled', 'order': 't-st-2', 'digest_hex': 'dst1', 'tx_hash': '0xdef'})
        got_st = st.take_now(self.d, FROM % '박씨-1002', 't-st', '네 알겠습니다.', '고맙습니다.', 'auto', T0, ev_id='m-st2')
        self.assertEqual((got_st[1]['path'], got_st[1]['kind']), ('after_checkout', '산'))
        st.commit(self.d, got_st[1], False, T0)
        # paid_seen + unsettled on same digest must NOT classify as '산'
        self.checkout_reply('t-un', 'm-un1')
        self.put('checkouts.jsonl',
                 {'event': 'paid_seen', 'order': 't-un', 'digest_hex': 'dun1', 'tx_hash': '0x999'},
                 {'event': 'unsettled', 'order': 't-un', 'digest_hex': 'dun1', 'post': True})
        got_un = st.take_now(self.d, FROM % '최씨-1003', 't-un', '네 알겠습니다.', '오늘은 그만 볼게요.', 'auto', T0, ev_id='m-un2')
        self.assertEqual((got_un[1]['path'], got_un[1]['kind']), ('after_checkout', '안 산'))
        st.commit(self.d, got_un[1], False, T0)
        # _paid edge cases (r1 I7): empty conv, refused, payments.jsonl paid_unsettled, and refunded orders -> False
        self.assertFalse(st._paid(self.d, ''))
        self.assertFalse(st._paid(self.d, None))
        self.checkout_reply('t-ref', 'm-ref1')
        self.put('checkouts.jsonl',
                 {'event': 'paid_seen', 'order': 't-ref', 'digest_hex': 'dref1', 'tx_hash': '0x111'},
                 {'event': 'refused', 'order': 't-ref', 'digest_hex': 'dref1'})
        self.assertFalse(st._paid(self.d, 't-ref'))
        self.put('checkouts.jsonl', {'event': 'paid_seen', 'order': 't-pu1', 'digest_hex': 'dpu1', 'tx_hash': '0x222'})
        self.put('payments.jsonl', {'kind': 'paid_unsettled', 'checkout_order': 't-pu1', 'tx_hash': '0x222'})
        self.assertFalse(st._paid(self.d, 't-pu1'))
        self.put('checkouts.jsonl', {'event': 'settled', 'order': 't-rf1', 'digest_hex': 'drf1', 'tx_hash': '0x333'})
        self.put('refunds.jsonl', {'order': 't-rf1', 'tx_hash': '0x444'})
        self.assertFalse(st._paid(self.d, 't-rf1'))
        # Positive said_paid forms (r1 I6): subject particle 가 and 잘 했어요
        for pos_paid in ('결제가 완료됐어요.', '결제가 끝났습니다.', '쌀 결제 잘 했어요.'):
            self.assertTrue(st.said_paid(pos_paid), pos_paid)
        # False-positive safety for said_paid (r1 I6): questions, competitor shops, prior visits, negations
        for i, not_paid_said in enumerate((
            '결제서 잘 받았어요. 그런데 기한이 짧아 이번 계란은 안 살게요.',
            '결제 안 했어요. 오늘은 보류할게요.',
            '지난번에 쌀 잘 샀어요. 오늘 계란은 비싸서 안 살게요.',
            '지난주에 쌀 잘 샀어요. 오늘은 안 살게요.',
            '이전에 여기서 잘 샀습니다. 오늘은 보류할게요.',
            '다른 가게에서 이미 샀어요. 여기는 안 살게요.',
            '딴 데서 구매했어요. 오늘은 안 살게요.',
            '혹시 제 결제 완료됐어요?',
            '결제 끝났어요?',
            '결제 완료되면 말씀드릴게요.',
        )):
            tid = f't-np{i}'
            self.checkout_reply(tid, f'm-np{i}')
            g = st.take_now(self.d, FROM % f'손님-{2000 + i}', tid, '네 알겠습니다.', not_paid_said, 'auto', T0, ev_id=f'n-np{i}')
            self.assertIsNotNone(g, not_paid_said)
            self.assertEqual(g[1]['kind'], '안 산', not_paid_said)
            st.commit(self.d, g[1], False, T0)


class SentOnly(unittest.TestCase):
    """12/02 owner 1202 (#14834): an ask is recorded only once the reply carrying it went. 01:06:40 강순옥-a520: op
    declined (close) wrote the asked row, the reply was refused ('reply only to this run's customer message'), 0 asks
    went and the day's one was spent."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.d, 'logs'))
        st._HELD.clear()                                                  # in flight: per process, not per test dir

    def put(self, *rows):
        with open(os.path.join(self.d, st.LOG), 'a', encoding='utf-8') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    def log(self):
        p = os.path.join(self.d, st.LOG)
        return [json.loads(x) for x in open(p, encoding='utf-8')] if os.path.exists(p) else []

    def test_a_model_line_whose_reply_was_refused_records_nothing(self):
        text = '알겠습니다. 무리해서 권하지 않을게요. ' + st.SURVEY_Q
        meta = {'kind': '안 산', 'sku': 'Gd0204ca5', 'item': '연두부300g×5팩', 'lost_deal': 'last_refusal'}
        row = st.take_model(self.d, FROM % '강순옥-a520', 't1', text, '오늘은 됐습니다.', meta, T0)
        self.assertEqual(self.log(), [])                                  # nothing before it goes
        st.commit(self.d, row, False)                                     # refused
        self.assertEqual(self.log(), [])
        self.assertFalse(st.asked_today('강순옥-a520', None, self.log(), {}, T0 + 60))   # the day is not spent
        row = st.take_model(self.d, FROM % '강순옥-a520', 't1', text, '', meta, T0 + 1260)   # 01:27 she came back
        st.commit(self.d, row, True, T0 + 1262)
        r = self.log()
        self.assertEqual([(x['status'], x['path'], x['kind'], x['sku'], x['lost_deal'], x['channel']) for x in r],
                         [('asked', 'model', '안 산', 'Gd0204ca5', 'last_refusal', 'reply')])
        # asked today now: the next model line comes out of the reply
        self.assertIsNone(st.take_model(self.d, FROM % '강순옥-a520', 't2', text, '', meta, T0 + 1300))
        self.assertEqual(st.strip_q(text), '알겠습니다. 무리해서 권하지 않을게요.')
        self.assertEqual(st.strip_q('네.\n\n' + st.SURVEY_Q), '네.')
        self.assertEqual(st.strip_q('네.'), '네.')

    def test_model_line_limits(self):
        q = '네. ' + st.SURVEY_Q
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't1', '네.', '', None, T0))         # no line
        self.assertIsNone(st.take_model(self.d, 'a person in your app', 't1', q, '', None, T0))
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't1', q, '그만 보내세요', None, T0))
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't1', q, '', None, T0, checkout_now=True))   # never with a checkout
        self.put({'ts': T0 - 9 * 86400, 'status': 'opt_out', 'customer': '최씨-0002'})
        self.assertIsNone(st.take_model(self.d, FROM % '최씨-0002', 't1', q, '', None, T0))
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't1', q, '', None, T0))   # review I1: no tool line
        a = st.take_model(self.d, FROM % '김씨-0001', 't1', q, '', {}, T0)
        self.assertEqual(a['kind'], '안 산')                              # no kind in meta, not paid
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't9', q, '', {}, T0 + 1))   # in flight
        st.commit(self.d, a, True, T0)
        self.assertIsNone(st.take_model(self.d, FROM % '김씨-0001', 't9', q, '', {}, T0 + 2))   # once a day
        b = st.take_model(self.d, ANON, 't-a', q, '', {'kind': '산'}, T0)
        self.assertEqual((b['customer'], b['conversation'], b['kind']), ('(익명)', 't-a', '산'))

    def test_first_no_reply_gets_the_line_after_it_went_never_with_a_checkout(self):   # 대표님 ③
        got = st.take_now(self.d, FROM % '강순옥-a520', 't1', '한 팩당 1,522크레딧꼴입니다.', '안 사겠심더', 'auto', T0,
                          first_no='Gd0204ca5', ev_id='m2')
        self.assertEqual(got[0], '\n\n' + st.SURVEY_Q)
        self.assertEqual((got[1]['path'], got[1]['sku'], got[1]['kind'], got[1]['lost_deal']),
                         ('first_no', 'Gd0204ca5', '안 산', 'first_no'))
        self.assertEqual(self.log(), [])
        st.commit(self.d, got[1], True, T0 + 3)
        self.assertEqual([x['path'] for x in self.log()], ['first_no'])
        self.assertIsNone(st.take_now(self.d, FROM % '강순옥-a520', 't1', '네', '', 'auto', T0 + 9, first_no='G2'))   # once
        self.assertIsNone(st.take_now(self.d, FROM % '이씨-0002', 't2', '결제서예요', '', 'auto', T0, checkout_now=True,
                                      first_no='G1'))                     # never with a checkout
        got = st.take_now(self.d, ANON, 't3', '대신 두부도 있어요.', '', 'auto', T0, first_no='G1')   # anonymous: its conv
        self.assertEqual((got[1]['customer'], got[1]['conversation']), ('(익명)', 't3'))

    def test_first_no_and_meta_read_from_the_tool_answers(self):
        args = {'op': 'declined', 'customer': FROM % '강순옥-a520', 'task': 't1-2', 'sku': 'Gd0204ca5'}
        re_offer = {'ok': True, 'result': {'ok': True, 'persuade': True, 'say_hint': '한 팩당 1,522크레딧꼴이에요.'}}
        self.assertEqual(st.first_no('restock_shoutout', args, re_offer), ('강순옥-a520', 't1', 'Gd0204ca5'))
        close = {'ok': True, 'result': {'ok': True, 'persuade': False, 'close': True, 'survey_ask': st.SURVEY_Q,
                                        'survey_meta': {'kind': '안 산', 'sku': 'Gd0204ca5', 'junk': 1}}}
        self.assertIsNone(st.first_no('restock_shoutout', args, close))
        self.assertIsNone(st.first_no('restock_shoutout', dict(args, op='want'), re_offer))
        self.assertIsNone(st.first_no('check_item_inventory', args, re_offer))
        self.assertEqual(st.survey_meta('restock_shoutout', args, close),
                         ('강순옥-a520', 't1', {'kind': '안 산', 'sku': 'Gd0204ca5'}))
        self.assertIsNone(st.survey_meta('restock_shoutout', args, re_offer))

    def test_a_correction_row_frees_the_day_and_nothing_else(self):     # owner 1202 C
        bogus = {'ts': 1796141200, 'status': 'asked', 'customer': '강순옥-a520', 'conversation': None, 'kind': '안 산',
                 'sku': 'Gd0204ca5', 'item': '연두부300g×5팩', 'channel': 'reply', 'lost_deal': 'last_refusal'}
        self.put(bogus)
        now = 1796141200 + 1260
        shout = {'customers': {'강순옥-a520': {'survey_asked': 1796141200.72}}}   # the old tool's mark, not read
        self.assertTrue(st.asked_today('강순옥-a520', None, self.log(), shout, now))
        self.put({'ts': now - 60, 'status': 'withdrawn', 'reason': 'not_sent', 'customer': '강순옥-a520',
                  'conversation': None, 'asked_ts': 1796141200, 'ref': None, 'ref_row': 1})
        self.assertFalse(st.asked_today('강순옥-a520', None, self.log(), shout, now))
        self.assertFalse(st.consumed({'customer': '강순옥-a520', 'ts': 1796141200, 'ref': 'x'}, self.log()))
        self.assertEqual(len(self.log()), 2)                              # nothing deleted
        self.assertEqual([r['status'] for r in sh.without_withdrawn(self.log())], [])   # the harness counts no ask
        other = dict(bogus, customer='김씨-0001')                          # another customer's ask stays
        self.put(other, {'ts': now, 'status': 'withdrawn', 'reason': 'not_sent', 'customer': '김씨-0001',
                         'asked_ts': 1796141201, 'ref': None})             # a different ask time: not this one
        self.assertTrue(st.asked_today('김씨-0001', None, self.log(), {}, now))
        self.assertTrue(self.log())
        t = (HERE / 'restock_shoutout' / 'logic.py').read_text(encoding='utf-8')
        self.assertIn("r.get('reason') == 'not_sent'", t)                 # the forged tool: the same rule
        self.assertNotIn("c['survey_asked'] = now", t)
        self.assertNotIn("c.get('survey_asked')", t)


class Correct(unittest.TestCase):
    """ops/survey_correct.py: the 01:06:40 강순옥-a520 ask (its reply refused) gets a not_sent row; a sent one does not."""
    def test_unsent_asks_get_one_correction_row(self):
        import subprocess
        st._HELD.clear()
        import survey_correct as sc
        t = 1796141200
        frm = FROM % '강순옥-a520'
        msgs = [{'dir': 'in', 'id': 'm627a01', 'task': 'c1', 'from': frm, 'text': '오늘은 됐습니다.', 'ts': t - 20},
                {'dir': 'out', 'id': 'm627a01', 'task': 'c1', 'text': '알겠습니다. 한 팩당 1,522크레딧꼴입니다.', 'ts': t - 7},
                {'dir': 'in', 'id': 'm9', 'task': 'c2', 'from': FROM % '김씨-0001', 'text': '안 살게요', 'ts': t},
                {'dir': 'out', 'id': 'm9', 'task': 'c2', 'text': '알겠습니다.\n\n' + st.SURVEY_Q, 'ts': t + 3},
                {'dir': 'out', 'id': 'm10', 'task': 'c3', 'text': '네', 'ts': t + 3}]
        survey = [{'ts': t, 'status': 'asked', 'customer': '강순옥-a520', 'conversation': None, 'kind': '안 산',
                   'channel': 'reply', 'lost_deal': 'last_refusal'},
                  {'ts': t + 1, 'status': 'asked', 'customer': '김씨-0001', 'conversation': None, 'kind': '안 산',
                   'channel': 'reply'},
                  {'ts': t + 2, 'status': 'asked', 'customer': '(익명)', 'conversation': 'c3', 'channel': 'next_reply',
                   'ref': 'first_no:c3:1'},
                  {'ts': t + 2, 'status': 'asked', 'customer': '박씨-0003', 'conversation': None, 'channel': 'a2a'},
                  {'ts': t - 86400 * 3, 'status': 'asked', 'customer': '옛씨-0004', 'channel': 'reply'}]
        rows = sc.judge(survey, msgs, t + 1800)
        self.assertEqual([(r['customer'], r['asked_ts'], r['ref'], r['reason'], r['status']) for r in rows],
                         [('강순옥-a520', t, None, 'not_sent', 'withdrawn'), ('(익명)', t + 2, 'first_no:c3:1', 'not_sent', 'withdrawn')])
        self.assertIn('0 out replies', rows[0]['evidence'])          # its only reply went 7 s before the row
        self.assertEqual(sc.judge(survey + rows, msgs, t + 1900), [])     # once
        live = st.live_asks(survey + rows)
        self.assertEqual([r['customer'] for r in live if r['status'] == 'asked'], ['김씨-0001', '박씨-0003', '옛씨-0004'])
        d = tempfile.mkdtemp()                                            # the script: dry run writes nothing, --apply once
        os.mkdir(os.path.join(d, 'logs'))
        for name, rs in (('survey.jsonl', survey[:1]), ('messages.jsonl', msgs[:2])):
            with open(os.path.join(d, 'logs', name), 'w', encoding='utf-8') as f:
                f.writelines(json.dumps(r, ensure_ascii=False) + '\n' for r in rs)
        cmd = [sys.executable, '-I', str(HERE / 'survey_correct.py')]
        dry = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
        self.assertIn('would append', dry.stdout)
        self.assertEqual(len(open(os.path.join(d, st.LOG), encoding='utf-8').read().splitlines()), 1)
        subprocess.run(cmd + ['--apply'], cwd=d, capture_output=True, text=True, check=True)
        again = subprocess.run(cmd + ['--apply'], cwd=d, capture_output=True, text=True, check=True)
        self.assertIn('corrected 0', again.stdout)
        got = [json.loads(x) for x in open(os.path.join(d, st.LOG), encoding='utf-8')]
        self.assertEqual([r['status'] for r in got], ['asked', 'withdrawn'])
        self.assertFalse(st.asked_today('강순옥-a520', None, got, {}, t + 1800))
        # 03:07 the harness wrote 무응답 for it before the correction: that row goes too, another 무응답 stays
        silent = [{'ts': t + 7221, 'status': '무응답', 'asked_ts': t, 'customer': '강순옥-a520'},
                  {'ts': t + 7221, 'status': '무응답', 'asked_ts': t + 1, 'customer': '김씨-0001'}]
        left = sh.without_withdrawn(got[:1] + silent + got[1:])
        self.assertEqual([(r['status'], r['customer']) for r in left], [('무응답', '김씨-0001')])


class Wiring(unittest.TestCase):
    def test_checkout_watch_and_the_kit_call_it_without_a_checkout_reply(self):
        cw = (HERE / 'checkout_watch.py').read_text(encoding='utf-8')
        self.assertLess(cw.index('lost_deal_auto import record'), cw.index('survey_trigger import scan'))
        self.assertLess(cw.index('survey_trigger import scan'), cw.index('survey_harness import run'))
        kit = (HERE / 'agent_kit_records.py').read_text(encoding='utf-8')
        i = kit.index('survey_trigger.take_for_reply(')
        self.assertIn('checkout_now=live', kit[i:i + 600])                           # after a checkout, never before
        self.assertIn('_had_checkout(logs', kit[i:i + 600])
        j = kit.index('survey_trigger.take_now(')                                 # 12/02 (1) and (4)
        self.assertLess(i, j)
        self.assertIn('not live', kit[i:j])
        self.assertIn('survey_trigger.sold_out(name, args, out)', kit)
        self.assertIn('par.sold_out = []', kit)
        self.assertIn('survey_trigger.sold_out_mark(so, ', kit)                        # review N1
        self.assertIn('survey_trigger.sold_out_for(', kit)
        self.assertIn("'auto'", kit[j:j + 400])
        self.assertIn('first_no=first_no_here(ev)', kit[j:j + 600])
        # 12/02: the ask row only once the reply went; a model-written line through take_model or out of the reply
        self.assertIn("survey_trigger.commit(logs.parent, asked, out == 'sent')", kit)
        self.assertLess(kit.index('out = reply(self, effective)'), kit.index("survey_trigger.commit(logs.parent, asked, out == 'sent')"))
        self.assertIn('survey_trigger.take_model(', kit)
        self.assertIn('survey_trigger.strip_q(text0)', kit)
        self.assertIn('survey_trigger.first_no(name, args, out)', kit)
        self.assertIn('par.first_no, par.survey_meta = [], []', kit)
        self.assertNotIn('survey_trigger.withdraw(', kit)
        self.assertLess(i, kit.index('out = reply(self, effective)'))
        goal = json.loads((HERE.parent / 'agent.json').read_text(encoding='utf-8'))['goal']
        self.assertIn('그 대화의 결제서보다 먼저 붙지는 않는다', goal)
        self.assertIsNone(re.search(r'알려 드려도 될까요|연락 동의 한 줄', goal))

    def test_cand2_5fe43bda_reply_and_customer_paying_guards(self):
        # cand2-1207-0910 (5fe43bda 08:11:05 임태훈-89af): settlement-processing reply & customer asking for next checkout
        # must both block take_for_reply() without false-positiving on completed past-tense settlement messages.
        self.assertTrue(st.reply_still_paying('아직 정산 처리 중입니다. 정산이 완료되면 배추김치 결제서를 보내드리겠습니다.'))
        self.assertTrue(st.reply_still_paying('취나물 정산 확인 중이라 잠시만 기다려 주세요.'))
        self.assertTrue(st.reply_still_paying('정산이 확인되면 바로 이어서 발급해 드리겠습니다.'))
        self.assertTrue(st.reply_still_paying('아직 정산이 완료되지 않았습니다.'))
        self.assertFalse(st.reply_still_paying('취나물 정산이 완료됐습니다. 이용해 주셔서 감사합니다.'))
        self.assertFalse(st.reply_still_paying('정산이 완료되어 감사합니다. 다음에도 찾아주세요.'))
        self.assertFalse(st.reply_still_paying('정산이 확인되었습니다. 좋은 하루 되세요.'))
        # R1 I4: additional pending-settlement phrasings + past-tense ASKING safety
        self.assertTrue(st.reply_still_paying('현재 정산 중입니다. 잠시만 기다려 주세요.'))
        self.assertTrue(st.reply_still_paying('결제 확인 중이니 잠시만 기다려 주세요.'))
        self.assertTrue(st.reply_still_paying('정산 완료되면 바로 보내드리겠습니다.'))
        self.assertTrue(st.reply_still_paying('정산 끝나면 이어서 발급해 드릴게요.'))
        self.assertTrue(st.reply_still_paying('정산 확인되는 대로 안내드릴게요.'))
        self.assertFalse(st.still_paying('아까 결제서 요청했던 거 잘 샀어요, 감사합니다.'))
        self.assertFalse(st.still_paying('결제서 요청드렸던 상품 잘 받았습니다.'))
        self.assertTrue(st.still_paying('네, 취나물 정산 완료됐는지 확인하고 김치 결제서 이어서 보내주세요.'))

        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'logs'))
            t = 1796600000
            frm = FROM % '임태훈-89af'
            st._HELD.clear()
            with open(os.path.join(d, st.PENDING), 'w', encoding='utf-8') as f:
                json.dump({'ts': t, 'pending': [{'ts': t - 1800, 'customer': '임태훈-89af', 'conversation': 'conv-old',
                                                 'kind': '산', 'sku': 'Gkal', 'item': '칼국수3팩', 'ref': 'sale:o-old'}]},
                          f, ensure_ascii=False)
            with open(os.path.join(d, 'logs', 'restock-shoutout.json'), 'w', encoding='utf-8') as f:
                json.dump({'customers': {}}, f)
            # Blocked by reply_still_paying on exact 08:11:05 wording
            r1 = st.take_for_reply(d, frm, '5fe43bda',
                                   '아직 정산 처리 중입니다. 정산이 완료되면 배추김치 결제서를 바로 보내드리겠습니다.',
                                   said='확인 부탁드려요', now=t)
            self.assertIsNone(r1)
            # Blocked by still_paying(said) even if shop reply is neutral
            r2 = st.take_for_reply(d, frm, '5fe43bda', '네, 잠시만 기다려 주세요.',
                                   said='네, 취나물 정산 완료됐는지 확인하고 김치 결제서 이어서 보내주세요.', now=t)
            self.assertIsNone(r2)
            # Completed past-tense reply with neutral customer thanks still attaches survey cleanly
            r3 = st.take_for_reply(d, frm, '5fe43bda',
                                   '취나물 정산이 완료됐습니다. 이용해 주셔서 감사합니다.',
                                   said='감사합니다', now=t)
            self.assertIsNotNone(r3)
            self.assertIn(st.SURVEY_Q, r3[0])
            # R1 M3b: take_model also blocks pending-settlement replies & active checkout asks
            st._HELD.clear()
            m_blk = st.take_model(d, frm, '5fe43bda',
                                  '정산 완료되면 바로 보내드리겠습니다.\n\n' + st.SURVEY_Q,
                                  said='확인 부탁드려요', meta={'kind': '산'}, now=t)
            self.assertIsNone(m_blk)

    def test_cand1_2110_new_visit_sold_out_asks_but_mid_purchase_still_blocked(self):
        # cand1-1207-2110: a new visit's '서명된 결제서 부탁' answered by a plain sold-out gets the '산' line;
        # 5fe43bda (same conversation had a checkout), offers, checkouts, refusals and checkout-use questions do not.
        WON_SAID = ('안녕하세요. 출근할 때 쓸 칫솔이나 일반 치약이 지금 실제 재고로 있나요? 상품명·가격과 살 수 있다면 '
                    '서명된 결제서를 알려주세요. 무염 소포장 견과류도 있으면 같이 확인 부탁드려요.')
        WON_REPLY = ('안녕하세요. 확인해 보니 칫솔, 일반 치약, 무염 소포장 견과류는 현재 재고가 없습니다. '
                     '해당 상품의 서명 결제서도 지금은 발급해 드릴 수 없습니다.')
        GAN_SAID = ('안녕하세요. 남편이랑 나눠 먹을 단팥빵 6개입 찾는데 오늘 실제 재고랑 등급, 소비기한, 가격 확인해 주세요. '
                    '셔틀콕도 있으면 알려주시고요. 확인 전에는 결제서 발급하지 말아 주세요.')
        GAN_REPLY = ('지난번 찾으시던 단팥빵, 이번에도 확인해 봤는데 현재 단팥빵 6개입과 셔틀콕은 재고가 없습니다. '
                     '확인 전에는 결제서를 발급하지 않겠습니다.')
        self.assertTrue(st.still_paying(WON_SAID))
        self.assertTrue(st.still_paying(GAN_SAID))
        t = 1796644055

        def setup(d, cust, checkouts=()):
            os.makedirs(os.path.join(d, 'logs'), exist_ok=True)
            st._HELD.clear()
            with open(os.path.join(d, st.PENDING), 'w', encoding='utf-8') as f:
                json.dump({'ts': t, 'pending': [{'ts': t - 2000, 'customer': cust, 'conversation': 'conv-sale',
                                                 'kind': '산', 'sku': 'Gtb', 'item': '칫솔세트', 'ref': 'sale:o-x'}]},
                          f, ensure_ascii=False)
            with open(os.path.join(d, 'logs', 'restock-shoutout.json'), 'w', encoding='utf-8') as f:
                json.dump({'customers': {}}, f)
            with open(os.path.join(d, 'logs', 'checkouts.jsonl'), 'w', encoding='utf-8') as f:
                for r in checkouts:
                    f.write(json.dumps(r) + '\n')

        yes = lambda: True
        for cust, said, reply in (('원나연-4531', WON_SAID, WON_REPLY), ('간경자-6a3b', GAN_SAID, GAN_REPLY)):
            with self.subTest(cust=cust), tempfile.TemporaryDirectory() as d:
                setup(d, cust)
                got = st.take_for_reply(d, FROM % cust, 'conv-new', reply, said=said, now=t, had_checkout=yes)
                self.assertIsNotNone(got)
                self.assertIn(st.SURVEY_Q, got[0])
                self.assertIn('칫솔세트', got[0])
        # BUY_INTENT only + plain sold-out in a new visit: asked
        with tempfile.TemporaryDirectory() as d:
            setup(d, '원나연-4531')
            self.assertIsNotNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new',
                                                   '두부는 지금 재고가 없습니다.', said='두부 있으면 살게요.', now=t,
                                                   had_checkout=yes))
        blocked = (
            # 5fe43bda: the same conversation had a (paid) checkout 30 s before
            ('5fe43bda', '네, 취나물 정산 완료됐는지 확인하고 김치 결제서 이어서 보내주세요.', '배추김치는 지금 재고가 없습니다.',
             [{'event': 'issued', 'ts': t - 30, 'order': '5fe43bda', 'holder': '5fe43bda', 'digest_hex': 'cc' * 32},
              {'event': 'paid_seen', 'ts': t - 8, 'order': '5fe43bda', 'digest_hex': 'cc' * 32}], False),
            # not a sold-out answer (clarifying question): the purchase goes on
            ('conv-new', WON_SAID, '어떤 용량을 찾으시는지 알려주시면 확인해 드릴게요.', [], False),
            # neutral reply (test_cand2 r2 wording)
            ('conv-new', WON_SAID, '네, 잠시만 기다려 주세요.', [], False),
            # an offer with a price after the sold-out
            ('conv-new', WON_SAID, '칫솔은 재고가 없습니다. 대신 치실은 2,100크레딧에 있어요.', [], False),
            # refusal of an issued checkout
            ('conv-new', '결제가 거절됐어요. 다시 보내 주세요.', '죄송해요, 지금은 재고가 없습니다.', [], False),
            # asks whether the issued checkout can still be used
            ('conv-new', '아까 받은 결제서 그대로 써도 되나요?', '그 상품은 이제 재고가 없습니다.', [], False),
            # the reply carries a checkout
            ('conv-new', WON_SAID, '칫솔은 재고가 없고 치약 결제서를 발급했습니다.', [], True),
        )
        for task, said, reply, cks, live in blocked:
            with self.subTest(said=said[:20], reply=reply[:20]), tempfile.TemporaryDirectory() as d:
                setup(d, '원나연-4531', cks)
                self.assertIsNone(st.take_for_reply(d, FROM % '원나연-4531', task, reply, said=said, now=t,
                                                    checkout_now=live, had_checkout=yes))
        # review r1 I1/I2: partial sold-out with something still on sale, negated / near sold-out wording
        for reply in ('칫솔은 재고가 없고 치약은 있어요. 결제서 드릴까요?',
                      '칫솔은 재고가 없지만 치약은 있습니다. 원하시면 결제서 발급해 드릴게요.',
                      '재고가 없지는 않아요. 치약 2개 남았어요.',
                      '재고 부족하지만 1개 남았어요. 바로 결제서 보내드릴게요.',
                      '곧 품절될 수 있어요. 지금 결제서 보내 드릴까요?',
                      '두부는 재고가 없어요. 대신 순두부가 있는데 그걸로 드릴까요?',
                      '현재 없는 건 칫솔뿐이고 치약은 있어요.',
                      '두부는 재고가 없어요. 대신 순두부 있어요.',
                      '칫솔은 품절 임박이라 하나 남았어요.',
                      # review r2 I1-r2 / I2-r2 / M3-r2
                      '칫솔은 재고가 없지만 치약은 3개 남았습니다.', '칫솔은 품절이고 치약은 3개 남았어요.',
                      '칫솔은 재고가 없습니다. 치약은 오늘 들어왔어요.', '칫솔은 재고가 없습니다. 치약은 구매 가능합니다.',
                      '칫솔은 재고가 없습니다. 치약 결제서 보내 드려요.', '칫솔은 재고가 없습니다. 치약은 발급해 드립니다.',
                      '칫솔은 재고가 없습니다. 치약 결제서 발급할게요.', '칫솔은 재고가 없습니다. 치약으로 보내겠습니다.',
                      '칫솔은 재고가 없습니다. 결제서 만들어 드릴게요.', '칫솔은 재고가 없습니다. 치약으로 바꾸시겠어요?',
                      '칫솔은 재고가 없습니다. 몇 개 필요하세요?', '칫솔은 재고가 없습니다. 비슷한 치약 보여 드릴게요.',
                      '현재 없는 건 칫솔뿐이고 치약은 남았습니다.', '지금 재고는 없고 30분 뒤 입고돼요. 그때 결제서 드릴게요.',
                      '칫솔은 품절 아니에요. 2개 남았어요.', '품절은 아니고 2개 남았습니다.',
                      '품절됐던 칫솔이 재입고됐어요. 바로 구매 가능합니다.', '다 팔렸다고 생각했는데 하나 남았네요.',
                      '재고가 없을 줄 알았는데 2개 남았어요.', '칫솔은 재고가 없습니다. 재입고되면 알려 드릴까요?',
                      '칫솔은 재고가 없습니다. 치약 확인해 볼게요',
                      # review r3 I1-r3 / M1 / M3
                      '칫솔은 재고가 없고 치약은 판매 중입니다.',
                      '칫솔은 품절이지만 치약은 판매 중이에요.',
                      '칫솔은 재고가 없고 치약은 충분합니다.',
                      '칫솔은 재고가 없고 치약은 넉넉해요.',
                      '칫솔은 재고가 없고 치약은 재고 3개입니다.',
                      '칫솔은 재고가 없지만 치약은 구매하실 수 있어요.',
                      '칫솔은 품절이고 치약은 1개뿐이에요.',
                      '칫솔은 재고가 없어요~ 치약은 판매중이에요~',
                      '칫솔은 재고가 없습니다 치약은 판매 중입니다',
                      '칫솔은 품절, 치약은 정상 판매합니다.',
                      '칫솔은 품절 아닙니다.',
                      '칫솔은 품절이 아닙니다.',
                      '칫솔은 재고가 없는 건 아니에요.',
                      '칫솔은 재고가 없는 게 아니라 창고에 보관 중이에요.',
                      '아직 다 팔렸진 않았어요.',
                      '곧 품절이에요.',
                      '칫솔은 거의 품절이에요.',
                      '재고가 곧 없어질 것 같아요.',
                      '지금은 재고가 없어지기 직전이라 서두르셔야 해요.',
                      '품절되지 않았습니다.',
                      '칫솔은 재고가 없습니다. 치약은 판매 중입니다.',
                      '칫솔은 재고가 없습니다. 치약은 재고 충분합니다.',
                      '칫솔은 재고가 없습니다. 치약으로 결제서 발급했습니다.',
                      '칫솔은 품절입니다. 치약 결제서는 아래에 첨부합니다.',
                      '칫솔은 품절입니다. 치약은 결제서 함께 보냅니다.',
                      '칫솔은 품절이라 치약 결제서만 발급해 뒀습니다.',
                      '칫솔은 재고가 없고 치약 결제서를 보냈습니다.',
                      '칫솔은 재고가 없어서 치약으로 결제서 만들었어요.',
                      '칫솔은 품절이고, 치약은 서명된 결제서로 처리했습니다.',
                      '죄송합니다 칫솔은 품절입니다 치약은 재고 있습니다',
                      '칫솔은 재고가 없습니다. 치약은 1,200크레딧입니다.',
                      ):
            with self.subTest(reply=reply), tempfile.TemporaryDirectory() as d:
                setup(d, '원나연-4531')
                self.assertIsNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new', reply, said=WON_SAID,
                                                    now=t, had_checkout=yes))
        # review r4 I1/I2/M1/M2: structural sentence rule (no predicate before the sold-out words, only a refusal after)
        R4_BLOCK = (
            '치약은 판매 중, 칫솔은 품절입니다.',
            '치약은 판매 중인데, 칫솔은 품절입니다.',
            '치약은 판매 중이지만, 칫솔은 재고가 없습니다.',
            '치약은 정상 판매 중이고, 칫솔은 품절입니다.',
            '치약은 3개뿐, 칫솔은 품절이에요.',
            '치약은 충분하지만, 칫솔은 재고가 없어요.',
            '치약은 판매중이나 칫솔은 품절입니다.',
            '치약은 판매 중이라서 괜찮고 칫솔만 품절입니다.',
            '치약 말고 칫솔은 품절입니다.',
            '치약은 구매하실 수 있는데 칫솔은 품절입니다.',
            '치약은 판매 중이고(1개), 칫솔은 품절입니다.',
            '치약은 판매 중이에요, 칫솔은 품절이에요.',
            '치약은 넉넉하고요, 칫솔은 품절이에요.',
            '치약은 판매 중이니까 칫솔만 품절입니다.',
            '치약은 판매 중이므로 칫솔만 재고가 없습니다.',
            '칫솔은 재고가 없고 치약은 판매 중이지만 칫솔 결제서는 발급해 드릴 수 없습니다.',
            '칫솔은 품절이라 결제서 발급이 어렵습니다만 치약은 판매 중입니다.',
            '칫솔은 재고가 없어 결제서는 드릴 수 없고 치약으로 결제해 주세요.',
            '칫솔은 품절입니다. 칫솔 결제서는 발급할 수 없고, 치약 결제서로 결제해 주세요.',
            '칫솔은 품절입니다. 결제서는 발급할 수 없지만 치약은 판매 중입니다.',
            '칫솔은 품절입니다. 결제서는 발급해 드릴 수 없으니 매장에서 구매해 주세요.',
            '칫솔은 품절입니다. 이미 보내 드린 치약 결제서로 결제해 주시면 됩니다.',
            '칫솔은 품절입니다. 칫솔 결제서는 보내지 않겠습니다만 치약 결제는 진행 중입니다.',
            '칫솔은 품절입니다 ㅠ 치약은 판매중',
            '칫솔은 품절입니다; 치약은 판매 중입니다',
            '칫솔은 품절입니다 / 치약은 판매 중입니다',
            '칫솔: 품절 / 치약: 판매 중',
            '칫솔 품절, 치약 판매 중',
            '- 칫솔: 품절',
            '칫솔은 품절이라 죄송합니다.',
            # review r5 I1 / M1
            '치약은 3개, 칫솔은 품절입니다.',
            '치약은 2개 남음, 칫솔은 품절입니다.',
            '치약 3개 보유, 칫솔은 재고가 없습니다.',
            '치약은 A등급 3개, 칫솔은 품절입니다.',
            '치약은 정상, 칫솔은 품절입니다.',
            '치약은 OK, 칫솔은 품절이에요.',
            '치약 O, 칫솔 품절입니다.',
            '치약은 바로 발송, 칫솔은 품절이에요.',
            '치약 제외 전부 품절입니다.',
            '치약 이외 모두 품절입니다.',
            '치약 외에는 전부 품절이에요.',
            '칫솔은 품절이라 치약 결제서 외에는 발급이 어렵습니다.',
            '기존 결제서 외 추가 발급은 어렵습니다.',
            '치약 결제서는 내일 오전까지 발급이 어렵습니다.',   # no sold-out sentence; r5 M1 deferral after one is accepted
            # review r6 I1 / M2
            '치약은 3개 칫솔은 품절입니다.',
            '치약 3개 칫솔 품절입니다.',
            '치약은 정상 칫솔은 품절입니다.',
            '치약 ○, 칫솔 품절입니다.',
            '치약 ◯, 칫솔은 품절입니다.',
            '치약 ✓, 칫솔 품절입니다.',
            '치약 ✔️, 칫솔 품절입니다.',
            '치약 세 개, 칫솔은 품절입니다.',
            '치약 두 개, 칫솔 품절입니다.',
            '치약 한 개, 칫솔 품절이에요.',
            '치약 몇 개, 칫솔 품절이에요.',
            '치약 소량, 칫솔 품절입니다.',
            '치약 여유, 칫솔 품절입니다.',
            '치약 넉넉, 칫솔 품절입니다.',
            '치약 재고 있음, 칫솔 품절입니다.',
            '치약 즉시 출고, 칫솔 품절입니다.',
            '치약 출고 가능, 칫솔 품절',
            '치약 바로 배송, 칫솔 품절입니다.',
            '치약 당일 출고, 칫솔은 품절입니다.',
            '치약 팔아요, 칫솔 품절입니다.',
            '치약 오케이, 칫솔 품절입니다.',
            '치약 ㅇㅋ, 칫솔 품절입니다.',
            '치약 OK 칫솔 품절입니다.',
            '치약 됩니다, 칫솔 품절입니다.',
            '치약 살 수 있고 칫솔 품절입니다.',
            '치약 남아, 칫솔 품절',
            '치약 재고 넉넉, 칫솔 품절입니다.',
            '치약 재고 많음, 칫솔 품절입니다.',
            '치약 많아, 칫솔 품절',
            '치약 많음, 칫솔 품절',
            '치약은 3개·칫솔은 품절입니다.',
            '치약 3개 · 칫솔 품절입니다.',
            '치약은 3개 | 칫솔은 품절입니다.',
            '치약은 3개 그리고 칫솔은 품절입니다.',
            '치약은 3개 + 칫솔은 품절입니다.',
            '치약은 3개 & 칫솔은 품절입니다.',
            '치약은 3개 → 칫솔은 품절입니다.',
            '치약은 3개와 칫솔은 품절입니다.',
            '치약은 3개 ― 칫솔은 품절입니다.',
            '치약은 3개，칫솔은 품절입니다.',
            '치약은 3개、칫솔은 품절입니다.',
            '치약 빼고 전부 품절입니다.',
            '치약 말고는 전부 품절이에요.',
            '치약 빼고 다 품절이에요.',
            '치약만 빼고 모두 품절입니다.',
            '치약 제하고 전부 품절입니다.',
            '치약을 뺀 나머지는 품절입니다.',
            '치약 외 품절입니다.',
            '치약 외엔 다 품절이에요.',
            '치약 이외엔 품절입니다.',
            '치약 빼곤 다 품절이에요.',
            '치약 뺀 나머지 품절입니다.',
            '치약 제외하고 품절입니다.',
            '치약 말곤 품절입니다.',
            '칫솔은 품절이라 결제서 발급이 어렵습니다 ㅠ 치약',
            '칫솔은 품절입니다 치약 3개',
            '칫솔은 품절이고 치약 3개입니다.',
            '칫솔은 품절이에요 치약은요',
            '칫솔은 품절입니다. 치약 3개.',
            '칫솔은 품절입니다. 치약 정상.',
            '칫솔은 품절입니다. 치약 ○.',
            '칫솔은 품절입니다. 치약 세 개.',
            '칫솔은 품절입니다. 앞서 드린 결제서는 그대로 유효합니다.',
            '칫솔은 품절이라 새 결제서는 발급이 어렵습니다.',
            '칫솔은 품절이라 추가 결제서는 발급해 드릴 수 없습니다.',
            '칫솔은 품절이라 칫솔 결제서는 따로 발급해 드릴 수 없습니다.',
            '칫솔은 품절이라 칫솔분 결제서는 빼고 발급이 어렵습니다.',
        )
        R4_PASS = (
            '안녕하세요. 확인해 보니 칫솔, 일반 치약, 무염 소포장 견과류는 현재 재고가 없습니다. 해당 상품의 서명 결제서도 지금은 발급해 드릴 수 없습니다.',
            '지난번 찾으시던 단팥빵, 이번에도 확인해 봤는데 현재 단팥빵 6개입과 셔틀콕은 재고가 없습니다. 확인 전에는 결제서를 발급하지 않겠습니다.',
            '죄송하지만 칫솔은 품절입니다.',
            '칫솔은 재고가 없어 결제서를 발급해 드릴 수 없습니다.',
            '칫솔은 품절입니다 :)',
            '칫솔은 품절이에요 ㅠㅠ',
            '칫솔은 현재 품절 상태입니다.',
            '칫솔은 품절된 상태입니다.',
            '칫솔은 품절되었습니다.',
            '칫솔은 품절됐어요.',
            '칫솔은 재고가 없는 상태입니다.',
            '칫솔은 지금 없어요.',
            '칫솔은 품절이라 결제서 발급이 어렵습니다.',
        )
        for reply in R4_BLOCK:
            with self.subTest(r4_block=reply):
                self.assertFalse(st._plain_sold_out(reply), reply)
        for reply in R4_PASS:
            with self.subTest(r4_pass=reply):
                self.assertTrue(st._plain_sold_out(reply), reply)
        # review r2 M1-r2: '드릴 수가 없습니다' is a refusal; plain sold-out wordings with an apology still ask
        for reply in ('죄송합니다. 칫솔은 품절입니다. 결제서는 발급해 드릴 수가 없습니다.',
                      '아쉽지만 칫솔과 치약은 지금 재고가 없어요.', '칫솔은 오늘 다 팔렸습니다.'):
            with self.subTest(reply=reply), tempfile.TemporaryDirectory() as d:
                setup(d, '원나연-4531')
                self.assertIsNotNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new', reply, said=WON_SAID,
                                                       now=t, had_checkout=yes))
        # review r2 M2-r2: a checkout stamped in the future (clock skew) counts as issued here
        with tempfile.TemporaryDirectory() as d:
            setup(d, '원나연-4531', [{'event': 'issued', 'ts': t + 30, 'order': 'conv-new', 'holder': 'conv-new',
                                     'digest_hex': 'ee' * 32}])
            self.assertIsNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new', WON_REPLY, said=WON_SAID,
                                                now=t, had_checkout=yes))
        # a checkout of this conversation older than CONV_CHECKOUT_SPAN no longer holds the line back
        with tempfile.TemporaryDirectory() as d:
            setup(d, '원나연-4531', [{'event': 'issued', 'ts': t - st.CONV_CHECKOUT_SPAN - 60, 'order': 'conv-new',
                                     'holder': 'conv-new', 'digest_hex': 'dd' * 32}])
            self.assertIsNotNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new', WON_REPLY, said=WON_SAID,
                                                   now=t, had_checkout=yes))
        # no conversation / unreadable checkout log (a directory in its place): fail closed; no log at all: none issued
        self.assertTrue(st._conv_had_checkout('/nonexistent-dir-xyz', None, t))
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'logs', 'checkouts.jsonl'))
            self.assertTrue(st._conv_had_checkout(d, 'conv-new', t))
            self.assertIsNone(st.take_for_reply(d, FROM % '원나연-4531', 'conv-new', WON_REPLY, said=WON_SAID,
                                                now=t, had_checkout=yes))
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(st._conv_had_checkout(d, 'conv-new', t))

    def test_dispute_benign_shopping_phrases_not_suppressed_and_replaced_closes_open_checkout(self):
        for benign in (
            '아직 결정 안 했는데 가격 알려주세요',
            '어제는 안 샀는데 오늘은 두부 살게요',
            '생각 안 했는데 괜찮네요',
            '배추김치 구매는 아직 안 했는데 고민 중이에요',
            '제가 찾는 게 아니네요, 다음에 살게요',
            '제가 원하는 게 아니라서 괜찮습니다',
            '저는 급한 게 아니에요, 재입고되면 알려주세요',
            '재고 확인 안 되나요?',
            '유통기한 확인이 안 돼서 여쭤봐요',
        ):
            with self.subTest(benign=benign):
                self.assertFalse(st.is_dispute(benign), benign)
        for real_dispute in (
            '결제 확인이 안 돼요',
            '입금 확인 안 됩니다',
            '제가 주문한 게 아닌데요',
            '제가 산 게 아닙니다',
            '주문 안 했는데 결제됐어요',
            '안 샀는데 출금됐습니다',
            '결제 안 한 거 같아요',
        ):
            with self.subTest(real_dispute=real_dispute):
                self.assertTrue(st.is_dispute(real_dispute), real_dispute)
        # Minor #1: 'replaced' closes the superseded checkout in _has_open_checkout
        t = 1796510000
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'logs'), exist_ok=True)
            with open(os.path.join(d, 'logs', 'checkouts.jsonl'), 'w', encoding='utf-8') as f:
                for row in (
                    {'event': 'issued', 'ts': t - 60, 'order': 'o-old', 'digest_hex': 'aa' * 32, 'holder': 'conv-rep'},
                    {'event': 'replaced', 'ts': t - 30, 'order': 'o-old', 'digest_hex': 'aa' * 32, 'replaced_by_digest': 'bb' * 32},
                ):
                    f.write(json.dumps(row) + '\n')
            self.assertFalse(st._has_open_checkout(d, 'conv-rep', t))

    def test_py39_syntax(self):
        import ast
        for f in ('survey_trigger.py', 'checkout_watch.py', 'survey_harness.py', 'contact_book.py', 'survey_correct.py'):
            ast.parse((HERE / f).read_text(encoding='utf-8'), f, feature_version=(3, 9))


if __name__ == '__main__':
    unittest.main()
