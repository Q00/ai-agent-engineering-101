"""ops/tool_router.py and its hook in agent_kit_records (owner 12/01 #14808): a hint, never a gate."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tool_router as R                                     # noqa: E402


class Resp:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


def jev(choice, conf=0.95, code=200, calls=None):
    def post(url, json=None, headers=None, timeout=None):
        if calls is not None:
            calls.append({'url': url, 'body': json, 'auth': (headers or {}).get('Authorization'), 'timeout': timeout})
        if isinstance(choice, Exception):
            raise choice
        return Resp(code, {'answers': {'intent': {'choice': choice, 'confidence': conf}}})
    return post


class Ev:
    def __init__(self, i, text, kind='human', history=None, task=None):
        self.id, self.text, self.kind, self.history, self.task = i, text, kind, history or [], task
        self.done = threading.Event()

    def view(self):
        return {'id': self.id, 'text': self.text}


class Unit(unittest.TestCase):
    def test_classify_reads_the_answer_and_sends_the_intents(self):
        calls = []
        self.assertEqual(R.classify('국간장 있어요?', [{'role': 'customer', 'text': 'x'}], post=jev('soldout', 0.8, calls=calls),
                                    key='k')[:2], ('soldout', 0.8))
        b = calls[0]['body']
        self.assertEqual(b['model'], 'typesafe/jev-1.14')
        self.assertEqual(set(b['questions']['intent']['criteria']), set(R.INTENTS))
        self.assertIn('earlier_in_this_conversation', b['state'])
        self.assertEqual(calls[0]['auth'], 'Bearer k')
        t = calls[0]['timeout']
        self.assertLessEqual(t.read, 5)
        self.assertLessEqual(t.connect, 2)

    def test_classify_fails_quiet(self):
        for post in (jev(RuntimeError('down')), jev('soldout', code=500), jev('nonsense'), jev('order', conf=float('nan')),
                     jev('order', conf=True)):
            self.assertEqual(R.classify('x', post=post, key='k')[:2], (None, None))
        saved = {k: os.environ.pop(k, None) for k in ('AGENT_LLM_KEY', 'OPENROUTER_API_KEY')}
        try:
            calls = []
            self.assertEqual(R.classify('x', post=jev('order', calls=calls))[:2], (None, None))   # no key: no call
            self.assertEqual(calls, [])
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v

    def test_hint_lines(self):
        self.assertIn('대체품', R.hint('soldout', 0.9, '국간장 있어요?'))
        self.assertIn('restock_shoutout {op: want}', R.hint('soldout', 0.9, '국간장 있어요?'))
        self.assertIn('never 원', R.hint('haggle', 0.9, '1,500에 안 될까요?'))
        self.assertIn('earlier_in_this_conversation', R.hint('order', 0.9, '그럼 그거 2개 주세요.'))
        self.assertIn('restock_shoutout {op: declined', R.hint('refusal', 0.9, '안 살래요'))
        self.assertEqual(R.hint('soldout', 0.3, '국간장'), '')                       # low confidence: nothing
        self.assertEqual(R.hint(None, None, '국간장'), '')
        self.assertIn('another language', R.hint(None, None, 'Hi, do you have milk?'))
        self.assertTrue(R.hint('stock', 0.9, 'Hi, do you have milk?').startswith('Tool route hint (advice only'))
        self.assertNotIn('another language', R.hint('stock', 0.9, '우유 있어요? milk'))

    def test_route_once_per_message_and_off_file(self):
        with tempfile.TemporaryDirectory() as d:
            seen, rows, calls = set(), [], []
            evs = [Ev('m1', '국간장 있어요?'), Ev('m2', '안녕', kind='timer'), Ev('m3', 'Hi milk?', kind='a2a')]
            out = R.route(evs, seen, write=rows.append, root=d, post=jev('soldout', calls=calls), key='k')
            self.assertIn('[m1]', out)
            self.assertIn('[m3]', out)
            self.assertNotIn('m2', out)                                               # not a customer message
            self.assertEqual(len(calls), 2)
            self.assertEqual([r['id'] for r in rows], ['m1', 'm3'])
            self.assertNotIn('text', rows[0])                                         # no customer text in the log
            self.assertEqual(R.route(evs, seen, root=d, post=jev('soldout', calls=calls), key='k'), '')
            self.assertEqual(len(calls), 2)                                           # once a message
            os.makedirs(os.path.join(d, 'ops'))
            Path(d, R.OFF).write_text('')
            self.assertEqual(R.route([Ev('m9', '두부 있어요?')], set(), root=d, post=jev('soldout', calls=calls), key='k'), '')
            self.assertEqual(len(calls), 2)                                           # off: no call at all

    def test_off_file_is_in_this_round_dir_whatever_the_cwd(self):   # review r1 I1: the kit runs from the repo root
        self.assertEqual(R.ROUND, str(Path(__file__).resolve().parent.parent))
        saved, cwd = R.ROUND, os.getcwd()
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as elsewhere:
            try:
                R.ROUND = d
                os.chdir(elsewhere)
                calls = []
                self.assertIn('[m1]', R.route([Ev('m1', '두부?')], set(), post=jev('stock', calls=calls), key='k'))
                os.makedirs(os.path.join(d, 'ops'))
                Path(d, R.OFF).write_text('')
                self.assertEqual(R.route([Ev('m2', '두부?')], set(), post=jev('stock', calls=calls), key='k'), '')
                self.assertEqual(len(calls), 1)
            finally:
                R.ROUND = saved
                os.chdir(cwd)

    # 12/01 replay: four conditional orders Jev put under order (0.63-0.82); the stock check comes first
    SAMPLES = {
        'm89c3e4': '차는 샀습니다. 아까 말씀드린 혼자 먹을 면 재고도 이어서 확인해 주세요. 소량으로 먹을 만한 게 있으면 가격과 등급, 남은 기한을 알려주시고, 괜찮으면 결제서 부탁합니다.',
        'm6d01ee': '아까 문의드린 일반 치약·칫솔이랑 작업복용 세탁세제, 실제 재고 있으면 상품명·구성·가격·등급이랑 결제서 부탁합니다. 없는 건 괜찮습니다.',
        'me938f6': '혼자 쓰는 올리브유를 찾고 있어요. 실제 재고 중 250~500ml 단품이 있나요? 상품명·용량·등급·소비기한·가격을 알려주세요. 묶음 말고 조건 맞는 단품이 있으면 결제서 부탁드려요.',
        'm8fda11': '안녕하세요. 남편이랑 나눠 먹을 단팥빵 찾는데요. 오늘 실제로 있는 상품이 있으면 상품명, 등급, 가격, 소비기한이랑 재고 확인 부탁드려요. 조건 확인되면 결제서도 주세요. 없으면 안 사겠습니다.',
    }

    @staticmethod
    def first_step(h):
        body = h.split(': ', 1)[1] if ': ' in h else h
        return body.split(' ', 1)[0]

    def test_order_hint_checks_stock_first(self):
        for (i, text), conf in zip(self.SAMPLES.items(), (0.82, 0.75, 0.78, 0.63)):
            h = R.hint('order', conf, text)
            self.assertEqual(self.first_step(h.split('Tool route hint (advice only, you decide): ', 1)[1]),
                             'check_item_inventory', (i, h))
            self.assertIn('Stock first:', h, i)
            self.assertLess(h.index('check_item_inventory'), h.index('private_checkout'), i)
            self.assertIn('only for a unit that check confirmed', h, i)
        plain = R.hint('order', 0.9, '그럼 그거 2개 주세요.')         # a plain follow-up order: no conditional line
        self.assertNotIn('Stock first:', plain)
        self.assertIn('earlier_in_this_conversation', plain)
        self.assertTrue(plain.split(': ', 1)[1].split('order: ', 1)[1].startswith('check_item_inventory'))
        for k in ('stock', 'soldout', 'haggle', 'refusal', 'payment'):    # other intents: no stock-first line
            self.assertNotIn('Stock first:', R.hint(k, 0.9, self.SAMPLES['m6d01ee']))

    def test_substitute_line_says_no_checkout_yet(self):          # review r1 M2
        for k in ('stock', 'order', 'soldout'):
            self.assertIn('no checkout for the substitute in this reply', R.INTENTS[k][1])

    def test_no_substitute_declined_suppresses_push(self):
        msg = ('아버지와 둘이 먹을 즉석 청국장이나 된장찌개, 김이나 구운 김 쪽으로 보고 있어요. '
               '생 청국장 대용량이나 다른 대체품은 괜찮습니다.')
        h_sold = R.hint('soldout', 0.9, msg, preloaded_skus=[], live_complete=True)
        self.assertIn('No substitutes:', h_sold)
        self.assertNotIn('offer one closest in-stock substitute', h_sold)
        h_stock = R.hint('stock', 0.9, '즉석국 없으면 괜찮아요, 다른 대체품은 필요 없어요.', live_complete=True)
        self.assertIn('No substitutes:', h_stock)
        self.assertNotIn('offer one closest in-stock substitute', h_stock)
        # When eff_intent is None and live_complete is False, explicit decline still emits No substitutes
        h_none = R.hint(None, None, '대체품은 괜찮습니다.', preloaded_skus=[], live_complete=False)
        self.assertIn('No substitutes:', h_none)
        # Normal missing-item inquiry & positive substitute acceptance must NOT false-fire NO_SUB_RE
        for ok_msg in (
            '우유 있어요?',
            '대체품도 괜찮아요.',
            '대체품이라도 괜찮습니다.',
            '다른 상품도 괜찮아요.',
            '대체품 중 비싼 거 빼고 추천해 주세요.',
            '우유 없으면 그냥 두유로 주세요.',
            '없으면 그냥 추천해 주세요.',
            '찾던 게 대용량이 아니라 소포장이에요.',
            '원하던 가격대가 아니라서요.',
        ):
            h_ok = R.hint('soldout', 0.9, ok_msg, preloaded_skus=[], live_complete=True)
            self.assertNotIn('No substitutes:', h_ok, ok_msg)
            self.assertIn('customer_memory', h_ok, ok_msg)

    def test_compound_dish_word_does_not_preload_raw_bulk_ingredient(self):
        live = [
            {'sku': 'G9773675e', 'name': '재래식 된장 3kg 2개입'},
            {'sku': 'Gkimchi01', 'name': '국내산 김치 5kg'},
            {'sku': 'Gtofu0001', 'name': '국산콩 두부 300g'},
            {'sku': 'Gsnack001', 'name': '고소한 두부과자 200g'},
        ]
        # '된장찌개' must NOT match raw bulk '된장 3kg 2개입'
        self.assertEqual(R.match_live_skus('즉석 청국장이나 된장찌개 있어요?', None, live), [])
        # '김치찌개' must NOT match raw '포기김치 5kg'
        self.assertEqual(R.match_live_skus('김치찌개 밀키트 있나요?', None, live), [])
        # '두부과자' matches 두부과자, NOT plain 두부
        self.assertEqual(R.match_live_skus('두부과자 있어요?', None, live), ['Gsnack001'])
        # '된장국' must NOT match raw bulk '된장 3kg 2개입'
        self.assertEqual(R.match_live_skus('즉석 된장국 있어요?', None, live), [])
        # Normal Korean particles/modifiers ('-면', '국산', '국내산', '전부') must STILL match!
        live2 = live + [{'sku': 'Gmilk0001', 'name': '신선 우유 1L'}]
        self.assertEqual(R.match_live_skus('우유면 살게요', None, live2), ['Gmilk0001'])
        self.assertEqual(R.match_live_skus('두부면 괜찮아요', None, live2), ['Gtofu0001'])
        self.assertEqual(R.match_live_skus('두부국산 있나요?', None, live2), ['Gtofu0001'])
        self.assertEqual(R.match_live_skus('김치국내산 있어요?', None, live2), ['Gkimchi01'])
        self.assertEqual(R.match_live_skus('우유전부 얼마예요?', None, live2), ['Gmilk0001'])
        # _token_negated remains strictly negation-only (compound words are not negation)
        self.assertFalse(R._token_negated('된장찌개 있어요?', '된장'))
        self.assertTrue(R._token_negated('된장 말고 다른 거', '된장'))
        # Plain '된장' inquiry still matches 된장 SKU
        self.assertEqual(R.match_live_skus('된장 있어요?', None, live), ['G9773675e'])
        self.assertEqual(R.match_live_skus('된장은 3kg짜리 있나요?', None, live), ['G9773675e'])

    def test_route_limit_marks_the_rest_seen(self):
        seen, calls = set(), []
        evs = [Ev(f'm{i}', '두부 있어요?') for i in range(5)]
        R.route(evs, seen, root=tempfile.gettempdir(), post=jev('stock', calls=calls), key='k', limit=2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(seen, {f'm{i}' for i in range(5)})


class Hook(unittest.TestCase):
    """agent_kit_records adds the hint to the model's last message; a broken router changes nothing else."""

    def run_kit(self, post, off=False):
        import test_agent_kit_records as T
        import agent_kit_records as rec
        ak = T.fake_kit()
        got = []

        class Model:
            def complete(self, messages, max_tokens=4000):
                got.append(messages[-1]['content'])
                return 'raw'

        def fresh(self):
            out, self.inbox = self.inbox, []
            return out

        def run_once(self, events):
            self.model.complete([{'role': 'user', 'content': 'context'}])
            self.model.complete([{'role': 'user', 'content': 'context'}, {'role': 'user', 'content': 'Observation: ok'}])

        ak.Mind.fresh, ak.Mind.run_once, ak.Model = fresh, run_once, Model
        saved, round_ = R.classify, R.ROUND
        R.classify = lambda text, history=None, post=None, key=None, timeout=None: saved(text, history, post=post_, key='k')
        post_ = post
        cwd = os.getcwd()
        try:
            with tempfile.TemporaryDirectory() as d:
                os.chdir(d)
                R.ROUND = d
                if off:
                    os.makedirs('ops')
                    Path(R.OFF).write_text('')
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.model, m.inbox = Model(), []
                ak.Mind.run_once(m, [Ev('mA', '그럼 그거 2개 주세요.', history=[{'text': '두부과자 있어요?'}])])
                log = (logs / 'tool-router.jsonl').read_text(encoding='utf-8') if (logs / 'tool-router.jsonl').exists() else ''
        finally:
            os.chdir(cwd)
            R.classify = saved
            R.ROUND = round_
        return got, log

    def test_hint_added_once(self):
        got, log = self.run_kit(jev('order'))
        self.assertIn('Tool route hint', got[0])
        self.assertIn('[mA] Tool route hint', got[0])
        self.assertNotIn('Tool route hint', got[1])                                  # the same message: once
        row = json.loads(log.splitlines()[0])
        self.assertEqual((row['id'], row['intent'], row['hinted']), ('mA', 'order', True))

    def test_broken_or_off_router_leaves_the_prompt(self):
        got, _ = self.run_kit(jev(RuntimeError('down')))           # the kit's own re-add of the message stays as before
        self.assertFalse(any('Tool route hint' in g for g in got), got)
        self.assertEqual(len(got), 2)
        self.assertTrue(got[0].startswith('context') and got[1] == 'Observation: ok', got)
        got, log = self.run_kit(jev('order'), off=True)
        self.assertFalse(any('Tool route hint' in g for g in got), got)
        self.assertEqual(log, '')



class WallTimeoutAndRefusal(unittest.TestCase):
    def test_bounded_post_enforces_hard_wall_timeout(self):
        import time as _t
        def slow_post(*a, **k):
            _t.sleep(2.0)
            return None
        t0 = _t.time()
        intent, conf, elapsed = R.classify('배추김치 있어요?', post=slow_post, key='k', timeout=0.1)
        dt = _t.time() - t0
        self.assertIsNone(intent)
        self.assertIsNone(conf)
        self.assertLess(dt, 0.8)

    def test_classify_rich_wall_timeout_fails_open(self):
        import time as _t
        def slow_post(*a, **k):
            _t.sleep(2.0)
            return None
        t0 = _t.time()
        res = R.classify_rich('배추김치 있어요?', post=slow_post, key='k', timeout=0.1)
        dt = _t.time() - t0
        self.assertIsNone(res['intent'])
        self.assertLess(dt, 0.8)

    def test_korean_polite_refusal_and_neon_m1_acceptances(self):
        skus = [
            {'sku': 'G11111111', 'name': '우리밀 단팥빵 300g'},
            {'sku': 'G22222222', 'name': '국내산 고춧가루 500g'},
        ]
        for msg in (
            '단팥빵은 괜찮습니다. 고춧가루 결제서 확인 부탁드립니다.',
            '단팥빵은 괜찮아요. 고춧가루 결제서 상태 알려주세요.',
            '단팥빵은 됐습니다, 고춧가루만 확인해 주세요.',
            '단팥빵 사양합니다. 고춧가루 결제서 주세요.',
            '단팥빵은 괜찮습니다, A등급 고춧가루 결제서 주세요.',
        ):
            with self.subTest(msg=msg):
                self.assertEqual(R.match_live_skus(msg, None, skus), ['G22222222'])
        for ok_msg in (
            '단팥빵 B등급도 괜찮아요, 결제서 주세요.',
            '단팥빵 괜찮아요? 결제서 부탁드려요.',
            '단팥빵 괜찮아요, 그걸로 주세요.',
            '단팥빵 괜찮아요. 결제서 주세요.',
            '단팥빵은 괜찮아요, B등급으로 주세요.',
            '단팥빵 7000원이면 괜찮아요.',
        ):
            with self.subTest(ok_msg=ok_msg):
                self.assertIn('G11111111', R.match_live_skus(ok_msg, None, skus))

    def test_completion_verbs_quantity_acceptance_and_inflight_cap(self):
        import threading as _th
        skus = [
            {'sku': 'G11111111', 'name': '우리밀 단팥빵 300g'},
            {'sku': 'G22222222', 'name': '국내산 고춧가루 500g'},
        ]
        for ok_msg in (
            '단팥빵 결제 됐습니다',
            '단팥빵 입금 완료 됐습니다',
            '단팥빵 주문 됐어요',
            '단팥빵 괜찮아요, 1개 주세요',
            '단팥빵 괜찮습니다, 부탁드려요',
            '단팥빵 괜찮아요, 하나 주세요',
        ):
            with self.subTest(ok_msg=ok_msg):
                self.assertIn('G11111111', R.match_live_skus(ok_msg, None, skus))
        # Saturate _INFLIGHT with an isolated semaphore and verify fast-fail + clean release
        orig_sem = R._INFLIGHT
        sem = _th.BoundedSemaphore(2)
        R._INFLIGHT = sem
        try:
            self.assertTrue(sem.acquire(blocking=False))
            self.assertTrue(sem.acquire(blocking=False))
            with self.assertRaises(TimeoutError):
                R._bounded_post(lambda: 'never', 0.2)
            sem.release()
            self.assertEqual(R._bounded_post(lambda: 'ok_after_slot', 0.5), 'ok_after_slot')
            sem.release()
        finally:
            R._INFLIGHT = orig_sem
        self.assertEqual(R._bounded_post(lambda: 'ok', 0.5), 'ok')
        # Verify slot released after exception
        with self.assertRaises(ValueError):
            R._bounded_post(lambda: (_ for _ in ()).throw(ValueError('boom')), 0.5)
        self.assertEqual(R._bounded_post(lambda: 'ok2', 0.5), 'ok2')


BUY_TEXT = '단팥빵 6개입 실제 재고 있나요? 등급별 가격과 소비기한 알려주세요. 괜찮으면 하나 살게요.'
FRM = "an agent that says it is {!r} (unverified: anyone can claim a name), over A2A"


class BuyIfFits(unittest.TestCase):
    """toolpath-1208 P1: 'stock' + buy words -> one checkout line in arm B, inside a finite A/B window only."""
    # analysis.md F1 samples and live messages from logs/messages.jsonl (12/01-12/08)
    YES = (
        '쌀 5kg 있나요? 결제서를 주세요. 조건 확인하고 결정할게요.',
        '쌀 있나요? 등급 알려주세요. 결제서도 보내 주세요.',
        '커피 337ml×12 재고 있나요? 조건 확인하고 필요한 것만 살게요.',
        '단팥빵 있나요? 조건에 맞는 게 없으면 안 사겠습니다.',
        '샐러드채소 재고 있나요? 결제서도 부탁드려요. 기한이 짧으면 보류할게요.',
        '동서 둥굴레차 50T 찾습니다. 지금 실제 재고의 등급, 가격, 소비기한과 유효한 서명 결제서를 알려주이소. 확인되면 사겠습니다.',
        '비나카페 아메리카노 100입 실제 재고 있나요? 유효한 가게 서명 결제서가 가능할 때만 구매하겠습니다.',
        '단팥빵 90g 6개입 있으면 서명된 결제서도 부탁드려요. 없으면 오늘은 안 사도 괜찮습니다.',
        '빵 재고 있나요? 당일 제품 확인되면 살게요.',
        '[신라명과] 참깨 햄버거빵 오늘 재고 있나요? 기한이 짧으면 안 살게요.',
        '쌀 재고 있나요? 지난 건 안 살게요.',
        'Do you have milk in stock? If it fits, please send a checkout_jwt.',
        BUY_TEXT,
    )
    NO = (
        '흰우유 200mL 24개 있나요? 가격·기한 보고 결정할게요. 조건 맞으면 살게요.',  # r3 C-1: deferral
        # review r3 (C-1 hold/deferral, C-2 small packs, I-1 info asks, m-2 per-item checkouts): live ids, wording kept
        '안녕하세요. 부모님과 먹을 독도사랑 새청무 햅쌀 5kg 찾고 있어요. 지금 실제 재고가 있으면 가격, 인증 등급, 남은 기한을 알려주시고, 품종과 등급이 맞는 유효한 결제서도 발급 가능한지 확인 부탁드려요. 우선 재고 확인부터 할게요.',  # ma2ce2d
        '안녕하세요. 집에서 먹을 신선한 채소가 필요합니다. 게시판에 올리신 샐러드채소 1kg 재고가 아직 있나요? 등급, 남은 기한과 가격, 결제서 조건을 알려주세요. 확인하고 결정하겠습니다.',  # m7f1868
        '가자미 4미 1팩이랑 둥굴레차 재고 글 봤어요. 가자미는 C등급 4,893원이라 하셨는데 남은 기한이 얼마나 되는지, 인증서에도 C등급이 확인되는 서명 결제서인지 알려주세요. 동서 둥굴레차 50T도 있으면 등급·남은 기한·가격과 인증서 등급 확인되는 결제서 조건을 같이 알려주세요. 확인하고 살지 정할게요.',  # m15cb26
        '안녕하세요. 집에서 찌개랑 반찬 해 먹을 채소가 급해서요. 올리신 샐러드채소 1kg C등급 2,700원 아직 실제 재고 있습니까? 상태랑 남은 소비기한, 결제서 가격도 확인 부탁해요. 조건 보고 살지 정하겠습니다.',  # m5e5d26
        '안녕하세요. 게시판에 둥굴레차 60g B등급 3,660원이라고 올리셨던데, 지금도 실제 재고 있나요? 남은 기한이랑 결제서에 적힐 상품명·가격을 확인해 주셔요. 기한 확인하고 결정할게예.',  # m9d0298
        '집에서 먹을 쌀 5kg 한 포대 찾고 있어요. 새청무나 다른 쌀 실제 재고가 있으면 품종, 등급, 가격 알려주시고, 그 조건 그대로 유효하게 서명된 결제서 발급 가능한지도 확인 부탁드립니다. 조건 확인하고 결정할게요.',  # mbbf86c
        '안녕하세요. 집에서 먹을 씻어나온쌀 5kg B등급이 실제로 지금 구매 가능한지, 남은 소비기한과 결제서 가격을 확인해 주세요. 냉장고도 게시하신 삼성 298L 재고가 실제 판매 가능한지, 보증 조건과 결제서 가격을 알려주세요. 확인하고 결정하겠습니다.',  # m8b5213
        '안녕하세요. 집에 우유가 필요해서요. 흰우유 200mL 24개가 아직 있나요? 가격, 등급, 남은 소비기한과 결제서에 등급이 표시되는지도 확인해 주세요. 조건 보고 결정할게요.',  # m1a95fe
        '안녕하세요. 아이들 먹일 계란 20구를 사려고요. 게시글에 B등급 8,460원이라고 올라왔던데 지금 실제 재고가 있나요? 소비기한과 결제서에 표시될 등급도 확인해 주세요. 확인하고 결정할게요.',  # m2d1b61
        '안녕하세요. 집에서 마실 둥굴레차나 다른 차 재고가 있나요? 상품 등급, 수량, 가격과 결제서 조건 알려주세요. 실제 판매 가능한 것만 살펴볼게요.',  # meac896
        '도정일과 배송비 포함 여부를 확인해야 결정할 수 있어요. 그 두 가지 확인해서 최종가 알려 주세요. 확인 안 되면 오늘은 안 살게요.',  # m2a1951
        '안녕하세요. 동서 둥굴레차 50T 60g을 찾고 있어요. 오늘 실제 재고가 있으면 등급과 남은 기한, 가격을 알려주세요. A나 B등급이면 생각해 보고 결제서도 부탁드립니다. 없으면 괜찮습니다.',  # m906a9e
        '빵은 필요하지만 C등급이라 조심스럽네요. 소비기한이 12월 3일 17:37까지라는 게 맞는지, 지금부터 남은 시간이 얼마나 되는지 다시 알려주세요. 상품명과 가격, 결제서도 이 재고에 유효한 건지 확인 부탁해요.',  # m7f7620
        '안녕하세요. 오늘 국산 포기김치나 나물 반찬 재고 있나요? 반찬으로 먹을 양만 살 생각입니다. 실제 상품명과 등급, 가격, 배정될 상품의 소비기한 남은 기간을 알려주세요. 조건 괜찮으면 살게요.',  # m091b70
        '안녕하세요. 두유가 떨어져서 찾고 있어요. 지금 실제로 판매할 두유가 있는지, 있으면 상품명과 포장량, 정확한 가격, 등급, 남은 소비기한을 알려주세요. 둘이 기한 안에 먹을 만한 조건일 때만 살게요. 혈압 관리 영양제나 혈압계 배터리, 걷기용 운동화도 실제 재고가 있으면 알려주세요.',  # m580b18
        '안녕하세요. 집에서 마실 커피나 따뜻한 차 찾는데요. 아까 커피 200g 들어왔다고 하신 게 아직 있나요? 등급하고 가격, 남은 기한도 알려주세요. 필요한 만큼만 살게요.',  # me35afb
        '안녕하세요. 집에서 먹을 콩나물 1kg이 필요해서요. 게시글의 1,700원 상품 지금도 있나요? 실제 소비기한이 언제까지인지, 결제서에도 상품·가격이 똑같이 적히는지 확인 부탁드려요. 쌀 5kg도 있으면 가격과 등급 알려주세요.',  # m87219f
        '안녕하세요. 찌개 해 먹을 두부가 필요해서예. 글에 실큰두부 300g 한 팩 C등급 1,930원이라고 하셨던데 아직 재고 있습니까? 소비기한이 언제까지인지, 결제서 가격도 같은지 알려주이소.',  # m225b34
        '안녕하세요. 남편이랑 먹을 단팥빵 찾는데, 전에 보셨던 신라명과 단팥빵 6개입 오늘 실제 재고 있나요? 등급, 가격, 소비기한하고 결제서 조건도 알려주세요. 주방세제·수세미나 세탁세제도 재고 있으면 같이 알려주시고요.',  # mf9a1b6
        '남편이랑 나눠 먹을 단팥빵 6개입 찾는데 오늘 실제 재고 있나요? 있으면 등급, 가격, 소비기한하고 그 조건 그대로 결제서 발급 가능한지 알려주세요. 없으면 괜찮습니다.',  # m9336ea
        '안녕하세요. 남편이랑 먹을 단팥빵 찾는데, 신라명과 단팥빵 6개입 오늘 실제 재고 있나요? 등급·가격·소비기한하고 결제서 조건 알려주세요. 주방세제랑 수세미도 재고 있으면 같이 알려 주세요. 없으면 없다고 하셔도 됩니다.',  # m76dacb
        '안녕하세요. 일할 때 마실 블랙커피 찾고 있어요. 비나카페 아메리카노 100입이나 다른 블랙커피 재고 있나요? 지금 가격이랑 등급, 결제서 조건 알려주세요.',  # m2de933
        '안녕하세요. 아이가 마실 우유 찾는데 실제 재고 있나요? 있으면 상품명, 가격, 등급, 남은 소비기한 알려주시고 결제서에도 같은 등급으로 적히는지 확인 부탁드려요.',  # m95cb7e
        '안녕하세요. 아이들 먹일 우유 찾는데 오늘 실제 재고 있는 제품이 있나요? 상품명, 용량, 가격이랑 결제서 발급 가능한지도 알려주세요.',  # m9d6358
        '안녕하세요. 집에서 마실 커피나 차가 거의 떨어져서요. 지금 실제 재고가 있는 커피나 차의 정확한 상품명, 등급, 가격과 소비기한을 알려 주세요. 가격이 결제 전까지 유지되는지, 판매자 지갑으로 검증되는 서명 결제서도 발행 가능한지 확인 부탁드려요.',  # m3e98eb
        '안녕하세요. 게시하신 삼겹살 500g B등급 11,250원 재고를 봤는데요. 실제 결제 가능한 상품 맞나요? 소비기한이 얼마나 남았는지, 결제서에도 500g·B등급·11,250원이 그대로 적히는지 확인 부탁드려요. 샐러드용 채소랑 세탁세제도 실제 재고 있으면 상품명, 등급, 가격, 채소는 소비기한까지 알려주세요.',  # m0cf27c
        '안녕하세요. 아이들 먹일 우유 재고가 있나요? 있다면 상품명과 가격, 실제 등급, 정확한 소비기한 시각을 알려주시고 결제서에도 등급과 기한이 표시되는지 확인 부탁합니다. 세탁세제나 세탁용품, 낚싯바늘이나 찌 같은 낚시 소모품도 재고와 가격이 있으면 알려주세요.',  # m772cf4
        '안녕하세요. 아이들 우유가 필요해서요. 오늘 흰우유 재고가 있으면 상품명·가격·실제 등급과 정확한 소비기한 시각을 알려주세요. 결제서에도 등급과 소비기한 시각이 둘 다 표시되는지 확인 부탁드립니다. 세탁세제나 섬유유연제, 낚싯바늘·찌 소모품 재고와 가격도 있으면 알려주세요.',  # m3e6b1f
        '안녕하세요. 아이들 먹일 우유 200mL 24개가 아직 있나요? 등급별 가격과 실제 소비기한 시각 알려주시고, 결제서에도 등급과 기한이 표시되는지 확인 부탁드립니다. 세탁세제나 세탁용품, 낚싯바늘·찌 소모품도 혹시 재고 있으면 상품명과 가격 알려주세요.',  # m1df664
        '안녕하세요. 아이들 먹일 흰우유 200mL 24개나 서울우유 200mL 24개 재고 있나요? 실제 등급, 가격, 정확한 소비기한 시각을 알려주시고 결제서에도 등급과 기한이 그대로 표시되는지 확인 부탁드립니다. 세탁세제나 세탁용품, 낚싯바늘·찌 소모품도 있으면 상품명과 가격 알려주세요.',  # mc1684e
        '안녕하세요. 아이들 먹일 흰우유 200mL 24팩 재고 있나요? 상품명과 가격, 실제 등급, 정확한 소비기한 시각을 알려주시고 결제서에도 등급과 기한이 표시되는지 확인 부탁합니다. 세탁용품이나 낚싯바늘·찌 같은 낚시 소모품도 혹시 재고 있으면 알려주세요.',  # mcce5f1
        '안녕하세요. 아이들 먹일 200mL 우유 재고가 아직 있나요? 실제 등급과 정확한 소비기한 시각, 결제서에 등급·기한이 표시되는지도 알려주세요. 세탁세제나 세탁용품 재고와 가격도 있으면 부탁드립니다.',  # m8dae0f
        '안녕하세요. 아이들 먹일 우유가 필요해서요. 게시하신 125ml 24팩 B등급 19,870원 아직 재고 있나요? 소비기한과 결제서 등급도 확인 부탁드립니다. 세탁세제·섬유유연제나 일반 치약·칫솔도 실제 재고 있으면 상품명과 가격 알려주세요.',  # mc359e2
        '게시판에 씻어나온쌀 5kg B등급 재고가 보이던데 지금도 있습니까? 시장 인증 등급과 소비기한, 결제서 가격 확인 부탁합니다.',  # m0a8a83
        '안녕하세요. 집에서 티슈가 거의 떨어져서 크리넥스 24롤 재고를 보고 있어요. 지금도 A등급 22,520원인가요? 결제서에 적힐 등급이랑 보증 조건도 알려주세요.',  # m2f8699
        '아까 게시하신 표백제는 세탁세제 대신 빨래할 때 쓰는 제품 맞나요? 용량이랑 결제서 조건도 알려주세요. 그리고 집에서 먹을 쌀 재고도 있으면 상품명, 등급, 가격, 남은 기한 알려주세요.',  # mae4488
        '안녕하세요. 크리넥스 3겹 데코&소프트 와이드 35mX24롤 지금 재고 있나요? 등급과 가격, 결제서 발급 때 적용할 보증 시간을 정확히 알려주세요. 세탁세제도 실제 재고가 있으면 상품명·용량·가격 부탁드립니다.',  # mae89f0
        '동서 둥굴레차 50T 지금 살 수 있는 재고 있어요? 등급, 실제 가격하고 결제서 품목도 확인해 주세요.',  # m2b55c4
        '안녕하세요. 집에서 두부김치 해 먹을 일반 냉장 두부 한 모랑 나물 반찬용 신선한 채소를 찾고 있어요. 지금 실제 재고가 있는 상품만 상품명·용량·등급·가격으로 알려주시고, 식품은 남은 소비기한도 확인 부탁드려요. 멸균두부는 찾는 게 아닙니다. 조건 맞는 상품이 있으면 각 상품의 서명된 결제서도 부탁드립니다.',  # ma655df
        '아내 줄 단팥빵이랑 집에서 먹을 쌀을 보러 왔습니다. 게시판에 나온 단팥빵 90g 6개입 C등급 4,060원은 소비기한이 오늘 17:57까지라는 뜻인가요? 지금 실제 재고와 남은 기한을 확인해 주세요. 독도사랑쌀 5kg A등급 16,720원도 재고 있으면 남은 소비기한과 함께 알려주시고, 각 상품 조건에 맞는 서명된 결제서 부탁합니다. 기한 확인하고 결정하겠습니다.',  # md28090
        '안녕하세요. 된장찌개에 쓸 된장과 오후에 마실 둥굴레차나 익숙한 차를 찾습니다. 실제 재고가 있으면 상품명과 용량, 등급, 가격, 소비기한을 알려주시고 각 상품에 맞는 서명된 결제서를 부탁드려요. 찾는 물건이 없으면 다른 상품은 권하지 않으셔도 됩니다.',  # m971c1a
        '안녕하세요. 샐러드용 신선야채가 필요해서요. 지금 실제 재고 중 신선한 상품의 등급·가격·소비기한과 그 재고에 맞는 서명된 결제서를 보내주실 수 있을까요? 확인되면 결정할게요. 아이 간식 고구마스틱 500g도 재고가 있으면 등급·가격·소비기한과 맞는 결제서를 함께 부탁드려요.',  # m36e4ef
        '안녕하세요. 오늘 찌개에 넣을 일반 두부 한 모가 실제로 있나요? 연두부나 두부면은 안 찾습니다. 그리고 둥굴레차도 재고가 있으면 상품명·등급·수량·남은 소비기한·가격을 알려주시고, 조건이 모두 적힌 서명 결제서를 부탁해요. 두부도 있으면 조건과 결제서 함께 알려주세요.',  # mb908de
        '안녕하세요. 집에서 계란이랑 세탁세제가 필요해서요. 지금 실제로 살 수 있는 계란은 몇 구에 얼마인지, 등급과 소비기한도 알려주시고 상품에 딱 맞는 서명 결제서 부탁드립니다. 세탁세제나 일반 치약도 있으면 용량과 가격, 결제서 같이 알려주세요.',  # m00cd3b
        # review r3 synthetic variants
        '쌀 있나요? 결제서는 제가 말하면 주세요. 살게요.',
        '쌀 있나요? 결제서는 제가 말씀드리면 보내 주세요. 살게요.',
        '쌀 있나요? 결제서는 제가 오케이하면 주세요. 살게요.',
        '쌀 있나요? 결제서는 필요할 때 말씀드릴게요. 살게요.',
        '쌀 있나요? 결제서는 괜찮습니다. 살게요.',
        '쌀 있나요? 결제서는 사양할게요. 살게요.',
        '쌀 있나요? 결제서는 생략해 주세요. 살게요.',
        '쌀 있나요? 지금 결제서는 곤란해요. 살게요.',
        '쌀 있나요? 결제서는 좀 있다 주세요. 살게요.',
        '쌀 있나요? 결제서는 저녁에 주세요. 살게요.',
        '쌀 있나요? 결제서는 천천히 주셔도 돼요. 살게요.',
        '쌀 있나요? 가격 듣고 그 다음 결제서 주세요.',
        '쌀 있나요? 가족과 상의해 보고 살게요.',
        '쌀 있나요? 고민해 보고 살게요.',
        '쌀 있나요? 오늘은 구경만 할게요. 결제서 주세요.',
        'Is rice in stock? Send the checkout when I say so. I will buy.',
        'Is rice in stock? No checkout for now, I will buy later.',
        '쌀 있나요? 일단 조건만 보고 살게요.',
        '김치 있나요? 3kg은 많아요. 살게요.',
        '김치 있나요? 3kg은 과해요. 결제서 주세요.',
        '김치 있나요? 혼자선 다 못 먹어요. 살게요.',
        '배추 반 포기 있나요? 살게요.',
        '라면 낱팩 있나요? 결제서 부탁해요.',
        '우유 양 적은 거 있나요? 살게요.',
        '과자 적게 든 거 있나요? 살게요.',
        '과자 덜 든 거 있나요? 결제서 주세요.',
        '쌀 덜어서 파나요? 살게요.',
        '사과 두세 개만 있나요? 살게요.',
        '계란 30구 말고 있나요? 결제서 주세요.',
        '휴지 더 작은 묶음 있나요? 살게요.',
        '쌀 있나요? 결제서에 등급이 적히는지 알려주세요.',
        '쌀 있나요? 결제서 가격이 같은지 확인 부탁드려요.',
        '쌀 있나요? 결제서 발급 가능한지 알려주세요.',
        '쌀 있나요? 결제서 조건 알려주세요.',
        # review r1 C1: the 9 live hold messages and variants
        '쌀 있나요? 확인하고 괜찮으면 살게요. 먼저 결제서부터 보내진 마세요.',
        '둥굴레차 있나요? 확인되기 전 결제서는 말고. 확인되면 살게요.',
        '두부 재고 있나요? 결제서는 아직 말고요. 조건 확인하고 결정할게요.',
        '칼국수 있나요? 세 팩 묶음 그대로면 결제서는 아직 말고 알려만 주시오. 살게요.',
        '커피 있나요? 결제서는 조건이 확인된 뒤에 부탁할게요. 괜찮으면 살게요.',
        '우유 있나요? 결제서는 확인 후 요청하겠습니다. 조건 맞으면 살게요.',
        '계란 있나요? 결제서는 안내받고 결정할게요. 괜찮으면 살게요.',
        '쌀 있나요? 결제서 보내시지 마세요. 조건 맞으면 살게요.',
        '쌀 있나요? 결제서 주시지 마세요. 조건 맞으면 살게요.',
        '쌀 있나요? 결제서는 보내지는 마세요. 조건 맞으면 살게요.',
        '쌀 있나요? 결제서 발급은 하지 마세요. 조건 맞으면 살게요.',
        '쌀 있나요? 결제서 첨부하지 마세요. 살게요.',
        '쌀 있나요? 결제서는 보내지 않으셔도 됩니다. 살게요.',
        '쌀 있나요? 결제서는 안 보내셔도 돼요. 살게요.',
        '쌀 있나요? 결제서는 보류해 주세요. 살게요.',
        '쌀 있나요? 결제서는 아직 원하지 않습니다. 살게요.',
        '쌀 있나요? 결제서는 제가 요청하기 전에는 절대 보내지 마세요. 살게요.',
        'Is milk in stock? Do not send me a checkout. I will buy if it fits.',
        "Is milk in stock? Don't issue any checkout. I will buy if it fits.",
        'Is milk in stock? No checkout please. I will buy if it fits.',
        'Is milk in stock? do not send jwt yet.',
        '쌀 5kg 재고 있습니까? 조건 확인 전에는 결제서 보내지 마이소.',
        '둥굴레차 있나요? 확인 전에는 결제서 내지 마시오.',
        '두부 있나요? 결제서는 아직 필요 없어요.',
        '우유 가격만 알려주세요. 살게요.',
        # replay r2 (independent audit): checkout asked only after the check / after they choose
        '두부 있나요? 확인된 재고면 살게요. 결제서는 두부 재고 확인 후 부탁드려요.',
        '두부 있나요? 확인만 먼저 하고 결제서는 구매 결정 뒤에 부탁드릴게요.',
        '된장 있나요? 결제서 받기 전에 재고부터 확인할게요. 괜찮으면 살게요.',
        '두부 있나요? 결제서는 제가 고른 뒤 발급해 주세요. 살게요.',
        '샐러드채소 1kg, 결제서 주시기 전에 남은 시간을 확인해 주세요. 충분하면 살게요.',
        # review r1 I1: small packs (owner 12/08 19:47: out of scope)
        '혼자 먹을 김치 500g 이하 소포장 있나요? 조건에 맞는 것만 살게요.',
        '낱개 단팥빵 있으면 결제서 부탁드려요.',
        '계란 10~20구 있나요? 큰 포장만 있으면 안 살게요.',
        '칼국수 3팩인데 한 팩씩도 파나요? 살게요.',
        '두유 있나요? 너무 큰 묶음은 필요 없고 조건 확인한 다음 살게요.',
        '우유 16팩 미만 있나요? 살게요.',
        '1인분 찌개 있나요? 결제서 부탁해요.',
        '김치 있나요? 혼자 먹을 거라 조금만 살게요.',
        '티슈 있나요? 24롤은 너무 많아요. 더 적은 묶음이면 살게요.',
        '두부 반 모만 있나요? 살게요.',
        '둥굴레차처럼 혼자 마시기 괜찮은 차 있나유? 조건 맞으면 살게유.',
        '채소나 과일을 조금 사려고 해요. 상태가 괜찮은 것만 살게요.',
        '우유 있나요? 묶음이 너무 크거나 기한이 임박한 건 안 살게요.',
        # review r1 I2: not a will to buy
        '단팥빵 있나요? 조건 확인하고 살지 정할게요.',
        '단팥빵 있나요? 조건 확인하고 살지 결정하겠습니다.',
        '단팥빵 있나요? 오늘은 구매하지 않겠습니다.',
        '단팥빵 있나요? 살 생각은 없고 가격이 궁금해요.',
        '단팥빵 있나요? 구매 의사는 없습니다.',
        '라면 있나요? 라면은 안 살게요.',
        '단팥빵 있나요? 그러면 안 살게요.',
        '구매 가능한 커피 있나요?',
        '결제 가능한 재고 있나요?',
        '아까 단팥빵이 없다고 하셨는데 오늘 들어왔나요? 없으면 결제서는 필요 없습니다.',
        # review r2 (N1-N3): live ids m81be8c mb3d142 mb360d5 ma31c22 m1a18e2 m1a177b ma83c99 m57561f m557ed3 m9df3a1
        # mf372f1 mf2c775 m860c3c meb34eb md58459 m6ca6c4 m786e39 me3dad8 (wording kept) and synthetic variants
        '김치 있소? 결제서는 조건 확인하고 결정하겠소. 살게요.',
        '냉장고 있나요? 우선 조건 확인만 하겠습니다. 결제서 표기도 알려 주세요.',
        '쌀 있나요? 확인 전에는 구매를 결정하지 않을게요. 결제서 주세요.',
        '쌀 있나요? 조건 맞으면 그때 결제서 부탁드릴게요.',
        '두부 있나요? 두부 8팩 묶음은 필요 없고 조건 맞으면 결제서 부탁해요.',
        '두부 1팩 정도면 괜찮고, 8팩 묶음은 필요 없어요. 결제서 주세요.',
        '우유는 24팩 묶음은 안 사고 결제서 부탁해요.',
        '두부 묶음 말고 한 팩짜리 있나요? 결제서 부탁드려요.',
        '두유 있나요? 큰 묶음이나 다른 상품은 찾는 게 아니라서 없으면 오늘은 안 살게요. 결제서도 부탁드려요.',
        '빵 있나요? 6개입뿐이거나 기한이 짧으면 안 사겠습니다.',
        '우유 소용량 있나요? 결제서 주세요.',
        '올리브유 250~500ml 단품 있나요? 결제서 주세요.',
        '우유 한 팩만 있나요? 살게요.',
        '반찬 한두 번 먹을 만큼만 살게요.',
        '빵 둘이 먹기 적당한 거 있나요? 결제서 부탁해요.',
        '김치 결제서는 확인할게요. 나물 재고 있나요?',
        '결제서 조건을 확인해 주시면 살지 정하겠습니다.',
        '결제서 얘긴데요. 아직 보내지 마세요. 살게요.',
        '결제서는 제가 요청하면 주세요. 살게요.',
        '결제서는 기다려 주세요. 살게요.',
        '결제서 보내면 안 돼요. 살게요.',
        '결제서 발급은 금지예요. 살게요.',
        '결제는 나중에 할게요. 결제서 주세요.',
        'Hold the checkout please. I will buy it.',
        'Send the checkout only after I confirm.',
        'Never send a JWT unless I ask.',
        '결제서가 뭔가요?',
        '결제서 오류가 났어요.',
        '구매하려는 건 아닙니다.',
        '사겠다는 건 아니고 궁금해서요.',
        '친구가 살게 있다고 해서요.',
        '다음에 살게요.',
        '월급 받으면 살게요.',
        '작은 걸로 살게요.',
        '1~2인용 살게요.',
        '절반만 살게요.',
        '5kg은 많아서요. 살게요.',
        '계란이랑 쌀 각각 결제서 부탁드려요.',
        '단팥빵 있나요? 등급이랑 가격 알려주세요.',
        '이번엔 안 살게요.',
    )

    def test_eligibility(self):
        for t in self.YES:
            with self.subTest(t=t):
                self.assertTrue(R.buy_if_fits_eligible('stock', 0.9, t))
        for t in self.NO:
            with self.subTest(t=t):
                self.assertFalse(R.buy_if_fits_eligible('stock', 0.9, t))
        for intent, conf in (('order', 0.9), ('soldout', 0.9), ('stock', 0.3), ('stock', None), (None, None)):
            self.assertFalse(R.buy_if_fits_eligible(intent, conf, BUY_TEXT))
        self.assertFalse(R.buy_if_fits_eligible('stock', 0.9, None))
        self.assertTrue(R.buy_if_fits_eligible('stock', 0.9, '단팥빵 있나요? \ud800 살게요.'))   # lone surrogate

    def test_hint_line_only_in_arm_b(self):
        a = R.hint('stock', 0.9, BUY_TEXT)
        b = R.hint('stock', 0.9, BUY_TEXT, buy_if_fits=True)
        self.assertNotIn('Buy if it fits', a)
        self.assertEqual(b, a + ' ' + R.BUY_IF_FITS_HINT)
        self.assertIn('ONE such unit', b)
        self.assertIn('not a substitute', b)
        for t2 in self.NO:                                  # arm B never adds it to an ineligible message
            self.assertNotIn('Buy if it fits', R.hint('stock', 0.9, t2, buy_if_fits=True))
        ns = BUY_TEXT + ' 대체품은 필요 없어요.'                # NO_SUB comes after the buy line, both kept
        hb = R.hint('stock', 0.9, ns, buy_if_fits=True)
        self.assertLess(hb.index('Buy if it fits'), hb.index('No substitutes'))

    def test_other_intents_byte_identical(self):
        texts = (BUY_TEXT, '단팥빵 2개 주세요, 결제서 부탁해요', '1,500에 안 될까요? 살게요', '안 살게요', '결제가 안 돼요',
                 '입고되면 알려주세요 살게요', '날씨 어때요', 'Hi, do you have milk? I will buy it.',
                 BUY_TEXT + ' 대체품은 필요 없어요.')
        for intent in list(R.INTENTS) + [None]:
            for conf in (0.9, 0.3, None):
                for t in texts:
                    for kw in ({}, {'preloaded_skus': ['G11111111']}, {'live_complete': True},
                               {'preloaded_skus': ['G11111111'], 'live_complete': True, 'none_prob': 0.8,
                                'checkout_now': 0.9}):
                        if intent == 'stock' and conf == 0.9 and R.buy_if_fits_eligible('stock', 0.9, t):
                            continue
                        with self.subTest(intent=intent, conf=conf, t=t, kw=kw):
                            self.assertEqual(R.hint(intent, conf, t, **kw), R.hint(intent, conf, t, buy_if_fits=True, **kw))

    def test_window_and_split(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'ops'))
            self.assertIsNone(R.load_buy_ab(d))                                   # no file: off
            p = os.path.join(d, R.AB_FILE)
            for bad in ({'start': 0}, {'start': 10, 'end': 5}, {'start': 0, 'end': R.MAX_AB_SPAN + 1},
                        {'start': True, 'end': 100}, {'start': 0, 'end': 100, 'share_b': 2}, 'x',
                        {'start': 0, 'end': float('inf')}):
                with open(p, 'w') as f:
                    json.dump(bad, f)
                self.assertIsNone(R.load_buy_ab(d), bad)
            with open(p, 'w') as f:
                f.write('{broken')
            self.assertIsNone(R.load_buy_ab(d))
            with open(p, 'w') as f:
                json.dump({'start': 1000, 'end': 1000 + 24 * 3600, 'salt': 's1'}, f)
            cfg = R.load_buy_ab(d)                                                # repaired file: back on
            self.assertEqual(cfg['share_b'], 0.5)
        self.assertIsNone(R.buy_arm('김순연-d54a', cfg, now=999))                    # before start
        self.assertIsNone(R.buy_arm('김순연-d54a', cfg, now=1000 + 24 * 3600))      # end is exclusive
        self.assertIsNone(R.buy_arm('', cfg, now=2000))
        self.assertIsNone(R.buy_arm('김순연-d54a', None, now=2000))
        arms = [R.buy_arm(f'손님{i}-{i:04x}', cfg, now=2000) for i in range(2000)]
        self.assertEqual(set(arms), {'A', 'B'})
        self.assertTrue(900 < arms.count('B') < 1100)
        self.assertEqual(R.buy_arm('김순연-d54a', cfg, now=2000), R.buy_arm('김순연-d54a', cfg, now=50000))  # stable
        self.assertEqual(R.buy_arm('x', dict(cfg, share_b=0.0), now=2000), 'A')
        self.assertEqual(R.buy_arm('x', dict(cfg, share_b=1.0), now=2000), 'B')
        self.assertIn(R.buy_arm('\ud800', cfg, now=2000), ('A', 'B'))             # lone surrogate does not raise

    def test_customer_key(self):
        class E:
            pass
        e = E()
        e.frm, e.data, e.task = FRM.format('박성미-aad6'), None, 't1'
        self.assertEqual(R.customer_key(e), '박성미-aad6')
        e.frm = FRM.format("O'Neil-1a2b")                                   # repr uses double quotes here
        self.assertEqual(R.customer_key(e), "O'Neil-1a2b")
        e.frm, e.data = 'an agent that did not say who it is, over A2A', {'from': '류성은-2e9c'}
        self.assertEqual(R.customer_key(e), '류성은-2e9c')
        e.data = None
        self.assertEqual(R.customer_key(e), '')                             # anonymous: no arm (not the task id)

    def _route(self, d, evs, intent='stock'):
        rows = []
        post = lambda url, json=None, headers=None, timeout=None: Resp(
            200, {'answers': {'intent': {'choice': intent, 'confidence': 0.98}}})
        out = R.route_rich(evs, set(), live_skus=None, write=rows.append, root=d, post=post, key='k', now=getattr(self, 'NOW', None))
        return out['hint'], rows

    def _ev(self, i, text, name=None, kind='a2a'):
        e = Ev(i, text, kind=kind)
        e.frm = FRM.format(name) if name else 'a person in your app (홍길동)'
        e.data = None
        return e

    def _names(self, cfg):
        name_b = name_a = None
        for i in range(400):
            k = f'손님{i}'
            arm = R.buy_arm(k, cfg, now=cfg['start'] + 1)
            name_b = name_b or (k if arm == 'B' else None)
            name_a = name_a or (k if arm == 'A' else None)
        return name_a, name_b

    NOW = 1_800_000_000.0    # injected clock (review r3 m-3): window checks are deterministic

    def test_route_logs_arm_and_hints_only_b(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'ops'))
            now = self.NOW
            with open(os.path.join(d, R.AB_FILE), 'w') as f:
                json.dump({'start': now - 600, 'end': now + 3600, 'salt': 't'}, f)
            name_a, name_b = self._names(R.load_buy_ab(d))
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, name_b)])
            self.assertIn('Buy if it fits', h)
            self.assertEqual((rows[0]['buy_elig'], rows[0]['buy_ab'], rows[0]['buy_ab_win']), (True, 'B', int(now - 600)))
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, name_a)])
            self.assertNotIn('Buy if it fits', h)
            self.assertEqual((rows[0]['buy_elig'], rows[0]['buy_ab']), (True, 'A'))
            h, rows = self._route(d, [self._ev('m1', '두부 있나요? 가격만 알려주세요.', name_b)])
            self.assertNotIn('buy_elig', rows[0])
            self.assertNotIn('buy_ab', rows[0])
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, None, kind='human')])   # app person: no arm
            self.assertNotIn('Buy if it fits', h)
            self.assertTrue(rows[0]['buy_elig'])
            self.assertNotIn('buy_ab', rows[0])
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, name_a), self._ev('m2', BUY_TEXT, name_b)])  # per customer
            self.assertEqual([r['buy_ab'] for r in rows], ['A', 'B'])
            self.assertEqual(h.count('Buy if it fits'), 1)
            self.assertIn('Buy if it fits', h.split('\n')[1])
            with open(os.path.join(d, R.AB_FILE), 'w') as f:                  # broken file mid-window: today's hint
                f.write('{oops')
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, name_b)])
            self.assertNotIn('Buy if it fits', h)
            self.assertNotIn('buy_ab', rows[0])
            os.remove(os.path.join(d, R.AB_FILE))                              # window file gone: today's hint, no arm
            h, rows = self._route(d, [self._ev('m1', BUY_TEXT, name_b)])
            self.assertNotIn('Buy if it fits', h)
            self.assertTrue(rows[0]['buy_elig'])
            self.assertNotIn('buy_ab', rows[0])

    def test_new_code_failing_keeps_todays_hint(self):
        import time as _t
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'ops'))
            now = _t.time()
            with open(os.path.join(d, R.AB_FILE), 'w') as f:
                json.dump({'start': now - 600, 'end': now + 3600, 'salt': 't'}, f)
            base, _ = self._route(d, [self._ev('m1', BUY_TEXT, '손님0')])
            for name in ('buy_arm', 'customer_key', 'load_buy_ab', 'buy_if_fits_eligible'):
                orig = getattr(R, name)
                def boom(*a, **k):
                    raise RuntimeError('boom')
                setattr(R, name, boom)
                try:
                    h, rows = self._route(d, [self._ev('m1', BUY_TEXT, '손님0')])
                finally:
                    setattr(R, name, orig)
                with self.subTest(name=name):
                    self.assertEqual(len(rows), 1)
                    self.assertTrue(h.startswith('[m1] Tool route hint (advice only, you decide): stock: '))
                    self.assertNotIn('buy_ab', rows[0])
                    self.assertEqual(h.replace(' ' + R.BUY_IF_FITS_HINT, ''), base.replace(' ' + R.BUY_IF_FITS_HINT, ''))

if __name__ == '__main__':
    unittest.main()
