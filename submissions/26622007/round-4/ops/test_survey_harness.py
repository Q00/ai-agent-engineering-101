import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import survey_harness as h

T0 = 1796130000


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'logs'))

    def put(self, *rs):
        with open(os.path.join(self.d, h.LOG), 'a', encoding='utf-8') as f:
            for r in rs:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    def read(self):
        return [json.loads(l) for l in open(os.path.join(self.d, h.LOG), encoding='utf-8')]

    def test_unanswered_ask_becomes_no_answer_once(self):
        self.put({'ts': T0, 'status': 'asked', 'customer': '김씨', 'kind': '산', 'sku': 'MILK'},
                 {'ts': T0, 'status': 'asked', 'customer': '이씨', 'kind': '안 산', 'sku': 'EGG'},
                 {'ts': T0 + 60, 'status': 'answered', 'customer': '이씨', 'kind': '안 산', 'good': '친절해요', 'bad': '가격이 비싸요', 'answer': '...'})
        h.run(self.d, T0 + 3600)
        self.assertFalse([r for r in self.read() if r['status'] == '무응답'])       # not yet 2 h
        h.run(self.d, T0 + 3 * 3600)
        h.run(self.d, T0 + 4 * 3600)
        silent = [r for r in self.read() if r['status'] == '무응답']
        self.assertEqual([(r['customer'], r['asked_ts']) for r in silent], [('김씨', T0)])

    def test_report_counts_topics_useful_and_candidates(self):
        rs = []
        for i in range(12):
            rs.append({'ts': T0 + i, 'status': 'asked', 'customer': f'c{i}', 'kind': '산'})
            rs.append({'ts': T0 + i + 1, 'status': 'answered', 'customer': f'c{i}', 'kind': '산', 'item': '우유',
                       'good': '답이 빨라요', 'bad': '가격이 비싸요' if i % 2 else '품절이 잦아요', 'answer': 'x'})
        rs.append({'ts': T0 + 50, 'status': 'answered', 'customer': 'z', 'kind': '안 산', 'good': '없어요', 'bad': None, 'answer': '없어요'})
        self.put(*rs)
        r = h.run(self.d, T0 + 100)
        text = open(r['report'], encoding='utf-8').read()
        self.assertIn('응답률', text)
        self.assertIn('쓸모 있는 답 12/13', text)
        self.assertIn('| 가격 | 0 | 6 |', text)
        self.assertIn('| 응답 속도 | 12 | 0 |', text)
        self.assertIn('1. **가격**', text)
        self.assertIn('2. **재고**', text)
        self.assertIsNone(h.run(self.d, T0 + 200)['report'])                     # same day, < 10 new answers

    def test_a2a_answers_not_counted_as_complaints(self):          # review M2
        self.put({'ts': T0, 'status': 'asked', 'customer': 'p', 'kind': '지난', 'channel': 'a2a'},
                 {'ts': T0 + 5, 'status': 'answered', 'customer': 'p', 'kind': '지난', 'channel': 'a2a',
                  'good': None, 'bad': None, 'answer': '가격이 싸서 좋아요'})
        text = open(h.run(self.d, T0 + 100)['report'], encoding='utf-8').read()
        self.assertIn('| 가격 | 0 | 0 |', text)
        self.assertIn('나뉘지 않은 A2A 답 1건', text)

    def test_an_answer_said_as_another_kind_is_not_a_bought_answer(self):   # 1202 survey-refuse (c), 조광수 20:07:27
        self.put({'ts': T0, 'status': 'asked', 'customer': '조광수-b49f', 'kind': '산', 'sku': 'G08f8a849'},
                 {'ts': T0 + 4, 'status': 'answered', 'customer': '조광수-b49f', 'kind': '산', 'sku': 'G5c96ee78',
                  'said_kind': '안 산', 'good': '쌀 품종과 등급, 가격을 먼저 알려줘서 좋았고', 'bad': '두부와 채소 재고가 없는 점',
                  'answer': 'x'},
                 {'ts': T0, 'status': 'asked', 'customer': '김씨', 'kind': '산', 'sku': 'MILK'},
                 {'ts': T0 + 5, 'status': 'answered', 'customer': '김씨', 'kind': '산', 'good': '빨라요', 'bad': '비싸요', 'answer': 'y'})
        text = open(h.run(self.d, T0 + 100)['report'], encoding='utf-8').read()
        self.assertIn('산 2/1', text)                                       # the 산 answer is 김씨's only
        self.assertIn('물음과 다른 종류로 기록된 답 1건', text)
        self.assertIn('- 물음 2 · 답 2', text)                               # still an answer to the ask

    def test_empty_log_writes_nothing(self):
        self.assertIsNone(h.run(self.d, T0)['report'])


    def test_severe_claim_auto_escalation_and_report_section(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'logs'), exist_ok=True)
            t = 1_800_000_000
            rows = [
                {'ts': t - 120, 'status': 'asked', 'customer': '남정욱-3bad', 'kind': '안 산'},
                {'ts': t - 60, 'status': 'answered', 'customer': '남정욱-3bad', 'kind': '안 산',
                 'asked_ts': t - 120, 'from_message': 'm91214b', 'item': '돼지고기1kg',
                 'good': '가격 안내',
                 'bad': '다른 상품명이 구매 결과에 찍혔고 환불도 안 된다는 점입니다.',
                 'answer': '다른 상품명이 구매 결과에 찍혔고 환불도 안 된다는 점입니다. 해결 전까지는 추가 구매하지 않겠습니다.'},
            ]
            with open(os.path.join(d, 'logs/survey.jsonl'), 'w', encoding='utf-8') as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
            out1 = h.run(d, now=t)
            self.assertEqual(out1['claims_escalated'], 1)
            alerts = [json.loads(l) for l in open(os.path.join(d, 'logs/claim-alerts.jsonl'), encoding='utf-8')]
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]['customer'], '남정욱-3bad')
            self.assertIn('오배송', alerts[0]['tags'])
            self.assertIn('환불', alerts[0]['tags'])
            self.assertIn('이탈위험', alerts[0]['tags'])
            md = open(out1['report'], encoding='utf-8').read()
            self.assertIn('## 긴급 클레임', md)
            # idempotent on rerun
            out2 = h.run(d, now=t + 60)
            self.assertEqual(out2['claims_escalated'], 0)
            self.assertFalse(os.path.exists(os.path.join(d, 'logs/alerts.jsonl')))


if __name__ == '__main__':
    unittest.main()
