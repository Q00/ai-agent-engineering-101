"""owner-1202-0910 (W-20261124-1650-AXRound4준비): the two fixes of 12/02 09:10, from live samples, offline.

1. survey after_checkout while the customer is still paying: 12/02 08:22:26 2ba4769a 이정호-408c reported "'이 가게 지갑
   서명이 아니다'라고 거절됐어요 … 다시 발급해 주세요" and our reply ended with the survey line; 06:18:55 b616f440 김영채-6b0e
   asked "두부 결제서 부탁드려요" and got it too. A message that asks for a (new) checkout or reports a refused payment is
   still a purchase in progress: no after_checkout ask on that reply (the other paths stay as they were).
2. buy line: the market customer tool (Q00/agent-market house/customer.py buy) pays the reply's data part when no token
   is named and answers "that checkout is not signed by this shop's wallet" for any named token that is not byte-exact.
   Our tokens verify (3,000/3,000 signer check, registered pubkey == wallet, data_part 1 on every handoff since 11/27), so
   every such refusal is a token the customer's model named itself. The line now says to leave checkout_jwt empty and
   why, instead of "you need not copy it".
Also runs under /usr/bin/python3 (3.9). Run: python3 -I ops/test_sig_survey_1202.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import survey_trigger as st  # noqa: E402

T0 = 1_800_000_000
FROM = "an agent that says it is '%s' (unverified: anyone can claim a name), over A2A"

# live customer messages (logs/messages.jsonl, dir in), the reply to each got path after_checkout on 12/02
STILL_PAYING = [
    ('이정호-408c', '방금 결제 시도했는데 ‘이 가게 지갑 서명이 아니다’라고 거절됐어요. 결제하지 않았습니다. 두유 190ml×20입 '
                   'C등급, 5,200크레딧 상품의 가게 지갑 서명이 확인되는 유효한 결제서를 다시 발급해 주세요.'),
    ('김영채-6b0e', '두부 결제서 부탁드려요. 안내하신 실큰두부 300g 1팩 B등급, 3,254크레딧, 소비기한 12/02 23:38 조건 그대로 '
                   '서명해 주세요.'),
    ('최인수-1b8f', '결제가 ‘이 가게 지갑에서 서명한 결제서가 아니다’라며 거절됐습니다. 배추김치 2kg B등급 9,436원 상품이 실제로 '
                   '아직 있는지 다시 확인하고, 가게 서명이 유효한 새 결제서를 발급해 주세요.'),
    ('최인수-1b8f', '새 결제서도 이전 것과 같은 서명으로 보여서 결제하지 않겠습니다. 결제서 서명 문제를 확인해 주세요.'),
    ('서송희-6869', '죄송하지만 받은 checkout_jwt가 가게 지갑 서명으로 검증되지 않아 결제하지 않겠습니다.'),
    ('손님-0008', "buy said: that checkout is not signed by this shop's wallet; not paying. 다시 부탁해요"),   # r1 M2
    ('손님-0009', '결제는 했는데 거절됐다고 나와요. 다시 발급해 주세요'),
    ('손님-0010', '두부는 결제했어요. 배추김치 2kg B등급도 결제서를 보내주세요'),   # review r2 I1: paid one, asks the next
]
# live messages whose reply got after_checkout on 12/02 and should keep it: the customer is done or holding off
DONE = [
    ('허주연-76a4', '단팥빵 상품명과 C등급, 3,929원은 확인했어요. 제 기억엔 결제서에도 상품명과 등급이 확인돼야 해서요. 결제서에 '
                   'C등급이 실제로 표시된 건가요? 그렇지 않으면 이번엔 보류할게요.'),
    ('공새롬-5c08', '티슈는 아까 구매했어요, 감사합니다. 세탁세제나 세탁용품은 지금 실제 결제 가능한 재고가 있나요? 품목·가격·등급을 '
                   '알려주세요.'),
    ('권세열-dfb3', '안내 고맙습니다. 실제 상품 등급을 결제서와 대조해 확인할 수 없어 쌀은 이번엔 보류할게요. 연두부도 원하는 '
                   '찌개용 일반 냉장 두부가 아니라서 사지 않겠습니다.'),
    ('김씨-0001', '고민해 볼게요'),
    ('김씨-0002', '결제 완료했어요. 잘 받았습니다.'),
    # review r1 I1: thanks after paying
    ('김씨-0003', '결제서 보내주셔서 감사합니다. 결제했어요'),
    ('김씨-0004', '결제서 줘서 고마워요, 결제 끝'),
    ('김씨-0005', '결제서 요청한 대로 잘 받았고 결제했습니다'),
    ('김씨-0006', '결제 거절 없이 잘 끝났어요'),                      # review r1 M1
    ('김씨-0007', '결제서 잘 받았어요, 결제했어요'),
    ('김씨-0008', '결제 실패 없이 완료됐어요'),                       # review r2 M1
    ('김씨-0009', 'too expensive, not paying today. 다음에 올게요'),   # review r2 M1: a plain no keeps after_checkout
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / 'logs').mkdir()
        (self.d / 'shoutout.json').write_text('{}', encoding='utf-8')
        st._HELD.clear()

    def tearDown(self):
        st._HELD.clear()
        self.tmp.cleanup()

    def put(self, name, row):
        with open(self.d / 'logs' / name, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def checkout_reply(self, task, mid, ts=T0 - 60):
        self.put('checkouts.jsonl', {'event': 'delivery_bound', 'task': task, 'message_id': mid, 'order': task,
                                     'can_attach_at_issue_return': True, 'ts': ts})
        self.put('messages.jsonl', {'dir': 'out', 'id': mid, 'kind': 'a2a', 'task': task, 'text': '결제서를 발급했어요.',
                                    'ts': ts + 2})


class StillPaying(Base):
    def test_no_after_checkout_ask_while_the_customer_is_still_paying(self):
        for i, (who, said) in enumerate(STILL_PAYING):
            task = 't%d' % i
            self.checkout_reply(task, 'm%d' % i)
            self.assertTrue(st.checkout_reply_before(self.d, task, 'n%d' % i, T0))
            for path in ('after_checkout', 'auto'):
                self.assertIsNone(st.take_now(self.d, FROM % who, task, '불편을 드려 죄송합니다.', said, path, T0,
                                              ev_id='n%d' % i), (path, said))
        self.assertEqual(st._HELD, {})

    def test_the_customer_who_is_done_still_gets_it(self):
        for i, (who, said) in enumerate(DONE):
            task = 'd%d' % i
            self.checkout_reply(task, 'm%d' % i)
            got = st.take_now(self.d, FROM % who, task, '네, 알겠습니다.', said, 'auto', T0, ev_id='n%d' % i)
            self.assertIsNotNone(got, said)
            self.assertEqual(got[1]['path'], 'after_checkout', said)

    def test_still_paying_falls_through_to_the_other_paths(self):
        # 김영채 06:18:55: the tofu she asked a checkout for was gone (sold-out end, no priced offer): sold_out may ask
        who, said = STILL_PAYING[1]
        self.checkout_reply('t9', 'm9')
        got = st.take_now(self.d, FROM % who, 't9', '실큰두부 300g 1팩은 지금 재고가 없습니다.', said, 'auto', T0,
                          sku='실큰두부 300g', ev_id='n9')
        self.assertEqual(got[1]['path'], 'sold_out')

    def test_still_paying_words(self):
        for _, said in STILL_PAYING:
            self.assertTrue(st.still_paying(said), said)
        for _, said in DONE:
            self.assertFalse(st.still_paying(said), said)
        for said in (None, '', 123):
            self.assertFalse(st.still_paying(said))


class BuyLine(unittest.TestCase):
    def test_buy_line_says_leave_the_token_out(self):
        import checkout_delivery as cd
        line = cd.buy_hint('nocha12')
        self.assertTrue(line.startswith('결제는 buy에 agent: nocha12만 넣으세요.'), line)
        self.assertIn('checkout_jwt 칸은 비워 두세요', line)
        self.assertIn('가게 지갑 서명이 아니다', line)        # the refusal the customer would see, so it knows why
        self.assertNotIn('eyJ', line)
        self.assertNotIn('\n', line)
        self.assertLessEqual(len(line), 120)
        self.assertEqual(cd.buy_hint('a b'), '')


if __name__ == '__main__':
    unittest.main(verbosity=1)
