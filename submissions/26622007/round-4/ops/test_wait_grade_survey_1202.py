"""12/02 06:10 check (W-20261124-1650-AXRound4준비 owner-1202-0610), from the day's real samples:
1) wait_note: a customer message of this run waiting WAIT_NOTE_AT s or more is named to the model (453599c4 03:57 nine
   vegetable lookups, reply at +99 s; 462b97ce 05:12 six lookups, reply at +107 s: both got the busy answer at 80 s).
2) sent_grade_line: the food checkout's signed 'C등급(가게 서명)' line (66098bb1 허주연 03:41) is logged, not ''.
3) food_reply_note no longer says the grade is on the first line (the first line is the checkout token).
4) survey_harness: 장준호-b547 06:02 answer mb6f49d, left unrecorded by the model, becomes the answer row.
Run: python -I ops/test_wait_grade_survey_1202.py"""
import json
import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agent_kit_records as rec  # noqa: E402
import survey_harness as h  # noqa: E402


class Ev:
    def __init__(self, id, at, kind='a2a', done=False):
        self.id, self.kind, self.at, self.done = id, kind, at, threading.Event()
        if done:
            self.done.set()


T = 1796150000.0


class WaitNote(unittest.TestCase):
    def test_453599c4_named_after_45s(self):
        evs = [Ev('m827ce6', T)]
        self.assertEqual(rec.wait_note(evs, T + 30, 80), '')                # early: nothing added
        note = rec.wait_note(evs, T + 52, 80)
        self.assertIn('m827ce6 has waited 52 s', note)
        self.assertIn('no more lookups first', note)
        self.assertIn('busy answer', note)
        self.assertEqual(rec.wait_note(evs, T + 85, 80), '')                # gone already: no use

    def test_answered_or_not_a2a_or_none(self):
        self.assertEqual(rec.wait_note([Ev('a', T, done=True), Ev('b', T, kind='market')], T + 60, 80), '')
        self.assertEqual(rec.wait_note(None, T, 80), '')
        self.assertEqual(rec.wait_note([object()], T, 80), '')              # odd event: ignored, no error

    def test_advice_says_reply_first_not_want(self):              # review r1 M5b
        note = rec.wait_note([Ev('a', T)], T + 50, 80)
        self.assertNotIn('want', note)
        self.assertIn('customer_memory update comes after the reply', note)

    def test_several_messages_each_once(self):
        a, b = Ev('ma655df', T), Ev('m62a650', T + 10)
        note = rec.wait_note([a, b, a], T + 60, 80)
        self.assertEqual(note.count('ma655df'), 1)
        self.assertIn('m62a650 has waited 50 s', note)


import base64  # noqa: E402
from checkout_delivery import Checkout, grade_free_reply  # noqa: E402

UNIT = 'u-19b33ee994aa'                     # 허주연 66098bb1 03:41 (repro_grade.out)


def token(claim='C', kind='food', grade=None, unit=UNIT):
    pl = {'item': 'G78043c87', 'price': 3929, 'claim': claim, 'unit': UNIT,
          'cert': {'kind': kind, 'unit': unit, 'grade': grade, 'expires_at': T + 7 * 3600}}
    return 'h.' + base64.urlsafe_b64encode(json.dumps(pl).encode()).decode().rstrip('=') + '.s'


class GradeLine(unittest.TestCase):
    def body(self, c):
        return ('checkout_jwt: ' + c.token + '\n구매 방법: ...\n'
                + grade_free_reply([c], set(), T + 10, {'G78043c87': '두부(국산 500g)'}) + '\n\n모델 문장')

    def test_food_signed_line_is_logged_as_composed(self):
        c = Checkout('o1', token(), T)
        b = self.body(c)
        self.assertIn('두부(국산 500g) · C등급(가게 서명) · 재고 ID ' + UNIT, b)
        self.assertEqual(rec.sent_grade_line(c, b), 'C등급(가게 서명)')

    def test_only_this_checkouts_claim_on_ungraded_food(self):
        c = Checkout('o1', token('B'), T)
        self.assertEqual(rec.sent_grade_line(c, 'x · C등급(가게 서명) · y'), '')        # another claim in the prose
        g = Checkout('o2', token('C', grade='C'), T)                                    # graded certificate: c.note only
        self.assertEqual(rec.sent_grade_line(g, 'x · C등급(가게 서명) · y'), '')
        n = Checkout('o3', token('C', kind='goods'), T)
        self.assertEqual(rec.sent_grade_line(n, 'x · C등급(가게 서명) · y'), '')

    def test_line_without_unit_term(self):                          # review r3 m1: unit not UNIT-shaped
        c = Checkout('o1', token(), T)
        self.assertEqual(rec.sent_grade_line(c, 'checkout_jwt: x\nC등급(가게 서명) · 가격 3,929크레딧'), 'C등급(가게 서명)')

    def test_model_quote_alone_is_not_the_line(self):              # review r2 m2: no product line (2 active)
        c = Checkout('o1', token(), T)
        self.assertEqual(rec.sent_grade_line(c, "결제서 답장의 'C등급(가게 서명)'이 가게가 서명한 등급이에요"), '')

    def test_graded_note_kept_and_none_when_absent(self):
        c = Checkout('o1', token(grade='B'), T, note='등급 근거: 시장 B')
        self.assertEqual(rec.sent_grade_line(c, 'x 등급 근거: 시장 B y'), '등급 근거: 시장 B')
        self.assertEqual(rec.sent_grade_line(Checkout('o1', token(), T), 'no grade here'), '')
        self.assertEqual(rec.sent_grade_line(Checkout('o1', 'not-a-jwt', T), 'C등급(가게 서명)'), '')


class FoodNote(unittest.TestCase):
    def test_not_first_line(self):
        note = rec.food_reply_note('C', {'x': 1}, '12/02 13:35 KST')
        self.assertNotIn('맨 앞 줄', note)
        self.assertNotIn('바로 아래', note)                     # review r1 I4: a 구매 방법 line can come between
        self.assertIn('맨 위는 결제 토큰 줄이고 구매 방법 줄이 이어질 수 있으며', note)
        self.assertIn("'상품명 · 등급 · 재고 ID · 가격'으로 시작하는 상품 줄", note)
        self.assertEqual(note.count('C등급(가게 서명)'), 1)                 # test_sales_text: said once
        self.assertNotIn('등급(가게 서명)', rec.food_reply_note(None, {'x': 1}, None))


ASK = {"ts": 1796158933, "status": "asked", "customer": "장준호-b547", "conversation": None, "kind": "안 산",
       "sku": "G146f9a0d", "item": None, "channel": "next_reply", "path": "first_no",
       "ref": "first_no:장준호-b547:1796158933", "lost_deal": "first_no"}
IN = {"dir": "in", "id": "mb6f49d", "kind": "a2a",
      "from": "an agent that says it is '장준호-b547' (unverified: anyone can claim a name), over A2A",
      "text": "좋은 점은 반찬용 두부와 다른 상품이라고 분명히 구분해 말씀해 주신 거예요. 아쉬운 점은 오늘 찾던 두부나 채소가 없다는 거네요. "
              "조건 맞는 재고가 생기면 알려주세요.", "data": None, "task": "29d7b6fb-9cc7-4fea-aad9-d530dd96e929",
      "ts": 1796158938.005}
OUT = {"dir": "out", "id": "mb6f49d", "kind": "a2a", "task": IN['task'], "text": "네, 고마워요.", "ts": 1796158952.42}


class SurveyFromMessages(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'logs'))

    def put(self, name, *rs):
        with open(os.path.join(self.d, name), 'a', encoding='utf-8') as f:
            for r in rs:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    def read(self):
        with open(os.path.join(self.d, h.LOG), encoding='utf-8') as f:
            return [json.loads(x) for x in f]

    def test_jang_answer_recorded_then_no_silence(self):
        other = dict(IN, id='mzz', **{'from': "an agent that says it is '박씨-1' over A2A"})
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, other, IN, OUT)
        h.run(self.d, ASK['ts'] + 60)                                      # model's turn first: nothing yet
        self.assertEqual([r['status'] for r in self.read()], ['asked'])
        h.run(self.d, ASK['ts'] + 6 * 60)
        ans = [r for r in self.read() if r['status'] == 'answered']
        self.assertEqual(len(ans), 1)
        self.assertEqual((ans[0]['customer'], ans[0]['from_message'], ans[0]['asked_ts']), ('장준호-b547', 'mb6f49d', ASK['ts']))
        self.assertIn('아쉬운 점은', ans[0]['answer'])
        h.run(self.d, ASK['ts'] + 3 * 3600)
        self.assertFalse([r for r in self.read() if r['status'] == '무응답'])
        self.assertEqual(len([r for r in self.read() if r['status'] == 'answered']), 1)   # once

    def test_model_recorded_or_no_cue_or_late_is_left(self):
        self.put(h.LOG, ASK, {'ts': ASK['ts'] + 20, 'status': 'answered', 'customer': '장준호-b547', 'answer': '...'})
        self.put(h.MESSAGES, IN)
        h.run(self.d, ASK['ts'] + 600)
        self.assertEqual(len([r for r in self.read() if r['status'] == 'answered']), 1)
        d2 = tempfile.mkdtemp()
        os.makedirs(os.path.join(d2, 'logs'))
        self.d = d2
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, dict(IN, text='두부 있어요? 010-1234-5678'), dict(IN, id='late', ts=ASK['ts'] + 20 * 60))
        h.run(self.d, ASK['ts'] + 3 * 3600)
        self.assertEqual([r['status'] for r in self.read()], ['asked', '무응답'])

    def test_split_and_channel(self):                              # review r1 I3
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, IN)
        h.run(self.d, ASK['ts'] + 600)
        a = [r for r in self.read() if r['status'] == 'answered'][0]
        self.assertEqual(a['channel'], 'a2a')
        self.assertTrue(a['good'].startswith('좋은 점은 반찬용 두부와'), a['good'])
        self.assertEqual(a['bad'], '아쉬운 점은 오늘 찾던 두부나 채소가 없다는 거네요.')
        self.assertEqual(h.split('두부 있어요? 아쉽네요'), (None, None))
        self.assertEqual(h.split('솔직히 말씀해주신 건 고맙심더. 아쉬운 점은 한과나 떡 재고가 없다는 거고예. 또 올게예.'),
                         (None, '아쉬운 점은 한과나 떡 재고가 없다는 거고예.'))   # 이정희-5163 (review r2 m3)
        self.assertEqual(h.same_conv('abc-2', 'abc'), True)
        self.assertEqual(h.split('재고 없다고 솔직하게 확인해 주신 점은 좋네요. 다만 생선 재고가 계속 없는 건 아쉽습니다. 들어오면 알려 주세요.'),
                         ('재고 없다고 솔직하게 확인해 주신 점은 좋네요', '다만 생선 재고가 계속 없는 건 아쉽습니다.'))   # 양선효 md56ec7

    def test_silence_replaced_by_the_answer(self):                 # review r1 I2: 김경열-9143 etc. already 무응답
        self.put(h.LOG, ASK, {'ts': ASK['ts'] + 7200, 'status': '무응답', 'asked_ts': ASK['ts'], 'customer': '장준호-b547'})
        self.put(h.MESSAGES, IN)
        h.run(self.d, ASK['ts'] + 7300)
        rs = self.read()
        self.assertEqual([r['status'] for r in rs], ['asked', '무응답', 'answered'])
        ans, silent = h.counted(h.without_withdrawn(rs))
        self.assertEqual((len(ans), len(silent)), (1, 0))
        h.run(self.d, ASK['ts'] + 9000)
        self.assertEqual(len(self.read()), 3)                       # once

    def test_stop_or_not_first_message_is_left(self):               # review r1 M2, M3
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, dict(IN, text='이제 이런 설문은 안 받을게요. 좋은 점 아쉬운 점 없어요'))
        h.run(self.d, ASK['ts'] + 600)
        self.assertFalse([r for r in self.read() if r['status'] == 'answered'])
        d2 = tempfile.mkdtemp()
        os.makedirs(os.path.join(d2, 'logs'))
        self.d = d2
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, dict(IN, id='m2', ts=IN['ts'] + 60, text='결제가 거절돼 불편해요, 다시 발급해 주세요'),
                 dict(IN, id='m1', text='두부 결제서 주세요'))        # out of order in the file: sorted by time
        h.run(self.d, ASK['ts'] + 600)
        self.assertFalse([r for r in self.read() if r['status'] == 'answered'])

    def test_model_answer_later_not_counted_twice(self):           # review r1 M4
        rs = [ASK, {'ts': IN['ts'], 'status': 'answered', 'customer': '장준호-b547', 'asked_ts': ASK['ts'],
                    'by': 'survey_harness', 'answer': 'x'},
              {'ts': ASK['ts'] + 900, 'status': 'answered', 'customer': '장준호-b547', 'answer': 'y'}]
        ans, _ = h.counted(rs)
        self.assertEqual([r['answer'] for r in ans], ['y'])

    def test_found_answer_rewrites_the_day_report(self):           # review r3 m2 (r2 m1)
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, IN)
        day = __import__('time').strftime('%Y-%m-%d', __import__('time').localtime(ASK['ts'] + 600))
        os.makedirs(os.path.join(self.d, h.OUT), exist_ok=True)
        with open(os.path.join(self.d, h.STATE), 'w', encoding='utf-8') as f:
            json.dump({'day': day, 'answers': 0, 'ts': 0}, f)
        out = h.run(self.d, ASK['ts'] + 600)
        self.assertEqual(out['answer_added'], 1)
        self.assertTrue(out['report'])
        self.assertIsNone(h.run(self.d, ASK['ts'] + 700)['report'])           # nothing new: no rewrite

    def test_anonymous_reissued_task(self):                         # review r3 m2 (r2 m4)
        ask = dict(ASK, customer=None, conversation='29d7b6fb', ref='x')
        self.put(h.LOG, ask)
        self.put(h.MESSAGES, dict(IN, **{'from': 'an agent over A2A', 'task': '29d7b6fb-2'}))
        h.run(self.d, ASK['ts'] + 600)
        a = [r for r in self.read() if r['status'] == 'answered']
        self.assertEqual([(r['customer'], r['from_message']) for r in a], [('(익명)', 'mb6f49d')])

    def test_contact_hidden(self):
        self.put(h.LOG, ASK)
        self.put(h.MESSAGES, dict(IN, text='아쉬운 점은 없어요. 연락은 010-1234-5678 이나 a.b@c.com'))
        h.run(self.d, ASK['ts'] + 600)
        a = [r for r in self.read() if r['status'] == 'answered'][0]['answer']
        self.assertNotIn('010-1234', a)
        self.assertNotIn('a.b@c.com', a)


if __name__ == '__main__':
    unittest.main()
