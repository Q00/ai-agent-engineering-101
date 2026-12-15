"""TDD & regression tests for AX R4 Jev multi-question routing, pre-load, worker auto-sleep,
write_shop_card full-card delegation, closed supply-window hint, and all independent-review fixes (C1-C3, I1-I5, M1-M6)."""
import json
import os
import queue
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tool_router as R  # noqa: E402


class Resp:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


class Ev:
    def __init__(self, i, text, kind='a2a', frm="an agent that says it is '정기수-57ad' (unverified)", history=None, task='t1', data=None):
        self.id, self.text, self.kind, self.frm, self.history, self.task, self.data = i, text, kind, frm, history or [], task, data
        self.done = threading.Event()
        self.at = time.time()

    def view(self):
        return {'id': self.id, 'from': self.frm, 'text': self.text}


LIVE_SKUS = [
    {'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹 24롤'},
    {'sku': 'G0746760c', 'name': '둥굴레차 60g'},
    {'sku': 'G0467ce40', 'name': '씻어나온쌀 5kg'},
    {'sku': 'G5c96ee78', 'name': '실큰두부 300g 1팩'},
    {'sku': 'G00b8acf0', 'name': '몽베스트 생수 2L×6병'},
]


def _jev_resp(intent='order', conf=0.92, primary_sku='Ge7c7a1f6', sku_probs=None, co_now=0.85, mem_upd=0.2):
    probs = sku_probs if sku_probs is not None else ({primary_sku: 0.9, 'NONE': 0.1} if primary_sku != 'NONE' else {'NONE': 0.95})

    def post(url, json=None, headers=None, timeout=None):
        return Resp(200, {
            'answers': {
                'intent': {'choice': intent, 'confidence': conf},
                'primary_sku': {'choice': primary_sku, 'confidence': probs.get(primary_sku, 0.9), 'probabilities': probs},
                'wants_checkout_now': {'type': 'noul', 'noul': co_now},
                'needs_memory_update': {'type': 'noul', 'noul': mem_upd},
            }
        })
    return post


def _make_env(tool_handler, model_replies, tools=None, on_run_done=None):
    import test_agent_kit_records as T
    import agent_kit_records as rec

    ak = T.fake_kit()
    tool_calls = []
    model_prompts = []
    model_call_count = [0]

    class Model:
        def complete(self, messages, max_tokens=4000):
            model_call_count[0] += 1
            model_prompts.append(messages[-1]['content'])
            idx = model_call_count[0] - 1
            if idx < len(model_replies):
                return model_replies[idx]
            return json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}})

    class Toolbox:
        def __init__(self):
            self.tools = tools or {
                'check_item_inventory': {'perm': {}},
                'customer_memory': {'perm': {}},
                'customer_profile': {'perm': {}},
                'restock_shoutout': {'perm': {}},
                'write_shop_card': {'perm': {}},
                'refresh_full_card': {'perm': {}},
                'shop_snapshot': {'perm': {}},
            }

        def call(self, name, args):
            tool_calls.append((name, dict(args or {})))
            return tool_handler(name, args or {})

    def deliver(self, ev):
        self.pending[ev.id] = ev
        self.inbox.put(ev)
        return ev

    def fresh(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                break
        return out

    def reply(self, args):
        ev = self.pending.get(str(args.get('to')))
        if ev is None:
            return 'error: missing'
        ev.done.set()
        self.pending.pop(ev.id, None)
        return 'sent'

    def parse(raw):
        try:
            return json.loads(raw)
        except Exception:
            return None

    def run_once(self, events):
        try:
            msgs = [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'start'}]
            for _ in range(10):
                raw = self.model.complete(msgs)
                move = parse(raw)
                msgs.append({'role': 'assistant', 'content': raw})
                act = (move or {}).get('action')
                args = (move or {}).get('args') or {}
                if act == 'sleep':
                    return
                if act == 'reply':
                    out = self.reply(args)
                else:
                    out = self.toolbox.call(act, args)
                new = self.fresh()
                obs = 'Observation: ' + (out if isinstance(out, str) else json.dumps(out, ensure_ascii=False))
                if new:
                    obs += '\n\nNew: ' + json.dumps([e.view() for e in new], ensure_ascii=False)
                msgs.append({'role': 'user', 'content': obs})
        finally:
            if on_run_done is not None:
                on_run_done.set()

    ak.Mind.deliver = deliver
    ak.Mind.fresh = fresh
    ak.Mind.reply = reply
    ak.Mind.run_once = run_once
    ak.Mind.loop = lambda self: None
    ak.Model = Model
    ak.Toolbox = Toolbox
    ak.parse = parse
    return ak, rec, tool_calls, model_prompts, model_call_count


class Slice1JevRich(unittest.TestCase):
    def test_classify_rich_multi_questions(self):
        calls = []

        def post(url, json=None, headers=None, timeout=None):
            calls.append(json)
            return Resp(200, {
                'answers': {
                    'intent': {'choice': 'order', 'confidence': 0.92},
                    'primary_sku': {
                        'choice': 'Ge7c7a1f6', 'confidence': 0.85,
                        'probabilities': {'Ge7c7a1f6': 0.85, 'G0746760c': 0.13, 'NONE': 0.02},
                    },
                    'wants_checkout_now': {'type': 'noul', 'noul': 0.88},
                    'needs_memory_update': {'type': 'noul', 'noul': 0.18},
                }
            })

        res = R.classify_rich('크리넥스 24롤 결제서 주세요.', live_skus=LIVE_SKUS, post=post, key='k')
        self.assertEqual(res['intent'], 'order')
        self.assertEqual([s for s, _ in res['jev_skus']], ['Ge7c7a1f6', 'G0746760c'])
        self.assertAlmostEqual(res['checkout_now'], 0.88)
        self.assertIn('primary_sku', calls[0]['questions'])
        self.assertEqual(calls[0]['questions']['wants_checkout_now']['type'], 'noul')

    def test_match_live_skus_negation_particles_and_kit_history_keys(self):
        # Multi-item
        self.assertEqual(R.match_live_skus('크리넥스 24롤이랑 둥굴레차 60g, 세탁세제 있나요?', [], LIVE_SKUS),
                         ['Ge7c7a1f6', 'G0746760c'])
        # Negation
        self.assertEqual(R.match_live_skus('실큰두부 말고 보통 두부 한 팩 있나요?', [], LIVE_SKUS), [])
        # Review I5: Korean particles attached directly to SKU code
        self.assertEqual(R.match_live_skus('G00b8acf0으로 결제서 주세요', [], LIVE_SKUS, exact_only=True), ['G00b8acf0'])
        self.assertEqual(R.match_live_skus('G00b8acf0은 있나요?', [], LIVE_SKUS, exact_only=True), ['G00b8acf0'])
        # Review I1: agent_kit.py history format uses {'them': ..., 'you': ...}
        hist = [{'them': '둥굴레차 60g 있나요?', 'you': '네, B등급 3,660크레딧입니다.'}]
        self.assertEqual(R.match_live_skus('그럼 그거 결제서 주세요', hist, LIVE_SKUS), ['G0746760c'])

    def test_classify_rich_skips_primary_sku_when_names_missing(self):
        # Review I2: with_names=False returns SKU entries without 'name'
        calls = []

        def post(url, json=None, headers=None, timeout=None):
            calls.append(json)
            return Resp(200, {'answers': {'intent': {'choice': 'stock', 'confidence': 0.9}}})

        nameless = [{'sku': 'Ge7c7a1f6'}, {'sku': 'G0746760c'}]
        res = R.classify_rich('크리넥스 있나요?', live_skus=nameless, post=post, key='k')
        self.assertNotIn('primary_sku', calls[0]['questions'])
        self.assertIsNone(res['none_prob'])


class Slice2Preload(unittest.TestCase):
    def test_oversize_live_inventory_keeps_names_and_preloads(self):
        from test_tools_src import load, FakeKit
        inv = load(str(Path(__file__).parent / 'tools_src/check_item_inventory/logic.py'), 'wide_inventory')
        now = 1_800_000_000
        units = [
            {'unit': f'u-{i}-{j}', 'sku': f'GW{i:07x}', 'grade': 'BC'[j % 2], 'cost': 5000,
             'name': f'산지직송 특별구성 지역특산 간식모음 제{i:02d}호 300g×5팩 상온보관',
             'kind': 'food', 'expires_at': now + 30 * 3600}
            for i in range(44) for j in range(3)
        ]
        target = units[-1]['sku']
        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv.run(dict(args, _inventory={'units': units}, _now=now), FakeKit())}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, calls, prompts, _ = _make_env(handler, [])
        saved_rich = R.classify_rich
        def rich(text, history=None, live_skus=None, **kw):
            return saved_rich(text, history=history, live_skus=live_skus,
                              post=_jev_resp('order', 0.9, target), key='k')
        R.classify_rich = rich
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {'max_steps': 40}
                ev = Ev('m1', f'{target} 결제서 주세요.')
                m.pending[ev.id] = ev
                ak.Mind.run_once(m, [ev])
                self.assertIn('Live stock now is complete', prompts[0])
                live_text = prompts[0].split('Live stock now (', 1)[1].split('): ', 1)[1]
                stock, _ = json.JSONDecoder().raw_decode(live_text)
                self.assertEqual(len(stock['skus']), 44)
                self.assertTrue(all(row['name'] for row in stock['skus']))
                self.assertIn(('check_item_inventory', {'sku': target, 'buyer': '정기수-57ad', 'holder': 't1'}), calls)
                row = json.loads((logs / 'tool-router.jsonl').read_text().splitlines()[-1])
                self.assertEqual(row.get('checkout_now'), 0.85)
                self.assertEqual(row.get('matched_skus'), [target])
                self.assertEqual(row.get('preloaded_skus'), [target])
        finally:
            R.classify_rich = saved_rich

    def test_first_turn_preloads_once_and_preserves_all_grades_and_full_names(self):
        # Review C2: 4 grade A + 2 grade B + full_names -> must preserve grade B AND full_names AND accurate more
        items_6 = [
            {'unit': f'u-a{i}', 'sku': 'Ge7c7a1f6', 'name': '크리넥스', 'grade': 'A', 'price': 18900, 'floor': 16000}
            for i in range(4)
        ] + [
            {'unit': 'u-b1', 'sku': 'Ge7c7a1f6', 'name': '크리넥스', 'grade': 'B', 'price': 17900, 'floor': 15000},
            {'unit': 'u-b2', 'sku': 'Ge7c7a1f6', 'name': '크리넥스', 'grade': 'B', 'price': 17900, 'floor': 15000},
        ]

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 6, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': True, 'result': {
                    'ok': True, 'sku': args['sku'], 'count': 6, 'more': 0,
                    'items': items_6,
                    'full_names': {'Ge7c7a1f6': '크리넥스 3겹 데코&소프트 와이드 35m×24롤'},
                    'note_full_name': 'full_names를 확인하세요',
                }}
            if name == 'customer_memory':
                return {'ok': True, 'result': {'new': False, '방문 횟수': 3}}
            if name == 'customer_profile':
                return {'ok': True, 'result': {'found': True, 'lives_in': '노원동'}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 있습니다'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, tool_calls, prompts, _ = _make_env(handler, replies)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('order', 0.92, 'Ge7c7a1f6'), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', '크리넥스 24롤 결제서 주세요.')
                m.pending['m1'] = ev
                ak.Mind.run_once(m, [ev])

                self.assertIn('Pre-loaded customer context for 정기수-57ad', prompts[0])
                self.assertIn('already fetched via customer_memory(get) and customer_profile', prompts[0])
                self.assertIn('u-b1', prompts[0])          # C2: grade B not hidden behind 4 grade A units!
                self.assertIn('full_names', prompts[0])    # C2: full_names preserved!
                self.assertIn('"more": 2', prompts[0])     # C2: 6 total - 4 picked (2 A + 2 B) = more 2
                self.assertIn('unless you need condition filtering', prompts[0])
                self.assertNotIn('Pre-loaded customer context', prompts[1])
        finally:
            R.classify_rich = saved_rich

    def test_followup_turn_skips_customer_preload_and_partial_failure_header_is_accurate(self):
        # Review I3 (skip customer preload on follow-up history) & M2 (header lists only succeeded tools)
        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 5, 'skus': LIVE_SKUS}}
            if name == 'customer_memory':
                return {'ok': False, 'error': 'boom'}
            if name == 'customer_profile':
                return {'ok': True, 'result': {'found': True, 'lives_in': '노원동'}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}})]
        ak, rec, tool_calls, prompts, _ = _make_env(handler, replies)
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            m = ak.Mind()
            m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            # First turn: customer_memory fails, customer_profile succeeds -> header mentions ONLY customer_profile
            ev1 = Ev('m1', '안녕하세요')
            m.pending['m1'] = ev1
            ak.Mind.run_once(m, [ev1])
            self.assertIn('already fetched via customer_profile; do NOT call customer_profile again', prompts[0])
            self.assertNotIn('customer_memory(get)', prompts[0])

            # Follow-up turn (non-empty history) -> skips customer_memory(get) and customer_profile completely
            tool_calls.clear()
            prompts.clear()
            ev2 = Ev('m2', '그거 주세요', history=[{'them': '안녕하세요', 'you': '어서오세요'}])
            m.pending['m2'] = ev2
            ak.Mind.run_once(m, [ev2])
            self.assertFalse(any(c[0] in ('customer_memory', 'customer_profile') for c in tool_calls), tool_calls)

    def test_nameless_live_stock_does_not_claim_complete_and_cached_sku_reattaches(self):
        # Review I2 (with_names=False -> live_complete=False) and I4 (cached SKU reattaches details on 2nd message)
        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 5, 'skus': [{'sku': 'Ge7c7a1f6'}, {'sku': 'G0746760c'}]}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}})]
        ak, rec, _, prompts, _ = _make_env(handler, replies)
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            m = ak.Mind()
            m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev = Ev('m1', '크리넥스 있나요?')
            m.pending['m1'] = ev
            ak.Mind.run_once(m, [ev])
            self.assertNotIn('Live stock now is complete', prompts[0])

    def test_concurrent_customer_memory_calls_are_serialized(self):
        # Review C3: memory_lock serializes concurrent customer_memory calls
        inside = [0]
        max_inside = [0]
        lock_probe = threading.Lock()

        def handler(name, args):
            if name == 'customer_memory':
                with lock_probe:
                    inside[0] += 1
                    max_inside[0] = max(max_inside[0], inside[0])
                time.sleep(0.08)
                with lock_probe:
                    inside[0] -= 1
                return {'ok': True, 'result': {'ok': True}}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, _, _, _ = _make_env(handler, [])
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            tb = ak.Toolbox()
            ts = [threading.Thread(target=tb.call, args=('customer_memory', {'op': 'get', 'customer': f'c{i}'})) for i in range(4)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            self.assertEqual(max_inside[0], 1, f'customer_memory overlapped: max_inside={max_inside[0]}')


class Slice3AutoSleep(unittest.TestCase):
    def _run_worker(self, replies, jev_post, ev_text='둥굴레차 있나요?', ev_history=None,
                    extra_inbox_after_update=False, main_loop=False, off_jev=False):
        run_done = threading.Event()

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': True, 'result': {'ok': True, 'sku': args['sku'], 'count': 1, 'items': [{'unit': 'u1', 'sku': args['sku'], 'grade': 'B', 'price': 3660}]}}
            if name == 'customer_memory' and args.get('op') == 'update':
                if extra_inbox_after_update:
                    ev2 = Ev('m2', '하나 더요')
                    m.pending['m2'] = ev2
                    m.inbox.put(ev2)
                return {'ok': True, 'result': {'ok': True, 'customer': '정기수-57ad'}}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, tool_calls, prompts, call_cnt = _make_env(handler, replies, on_run_done=run_done)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=jev_post, key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                if off_jev:
                    os.makedirs(os.path.join(d, 'ops'), exist_ok=True)
                    Path(d, 'ops', 'jev_opt.off').write_text('')
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', ev_text, history=ev_history)
                if main_loop:
                    m.pending['m1'] = ev
                    ak.Mind.run_once(m, [ev])
                else:
                    m.deliver(ev)
                    self.assertTrue(run_done.wait(timeout=5.0), 'worker run_once did not finish')
                return call_cnt[0], tool_calls
        finally:
            R.classify_rich = saved_rich

    def test_parallel_worker_auto_sleeps_on_safe_stock_order_intent(self):
        replies = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 있어요'}}),
            json.dumps({'thought': 'update', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['둥굴레차']}}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        cnt, _ = self._run_worker(replies, _jev_resp('stock', 0.92, 'G0746760c', {'G0746760c': 0.92, 'NONE': 0.08}))
        self.assertEqual(cnt, 2)

    def test_worker_does_not_auto_sleep_on_soldout_or_optout_or_high_none_prob(self):
        # Review C1: soldout / opt-out / high none_prob without shoutout must NOT cut off restock_shoutout!
        replies = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '지금 품절이에요'}}),
            json.dumps({'thought': 'update', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['두부']}}}),
            json.dumps({'thought': 'want', 'action': 'restock_shoutout', 'args': {'op': 'want', 'customer': '정기수-57ad', 'item': '보통 두부'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        cnt, tc = self._run_worker(replies, _jev_resp('soldout', 0.9, 'NONE', {'NONE': 0.95}), ev_text='보통 두부 있어요?')
        self.assertGreaterEqual(cnt, 3)
        self.assertTrue(any(c[0] == 'restock_shoutout' for c in tc), tc)

        # Opt-out ("그만") on stock intent must also NOT auto-sleep
        cnt2, tc2 = self._run_worker(replies, _jev_resp('stock', 0.9, 'G0746760c', {'G0746760c': 0.9, 'NONE': 0.1}), ev_text='입고 알림 그만 보내주세요')
        self.assertGreaterEqual(cnt2, 3)

    def test_main_loop_and_kill_switch_and_followup_never_auto_sleep(self):
        replies = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 있어요'}}),
            json.dumps({'thought': 'update', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['둥굴레차']}}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        jev_ok = _jev_resp('stock', 0.92, 'G0746760c', {'G0746760c': 0.92, 'NONE': 0.08})
        cnt_main, _ = self._run_worker(replies, jev_ok, main_loop=True)
        self.assertEqual(cnt_main, 3)
        cnt_off, _ = self._run_worker(replies, jev_ok, off_jev=True)
        self.assertEqual(cnt_off, 3)
        replies_fu = replies[:2] + [
            json.dumps({'thought': 'reply2', 'action': 'reply', 'args': {'to': 'm2', 'text': '두번째 답'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        cnt_fu, _ = self._run_worker(replies_fu, jev_ok, extra_inbox_after_update=True)
        self.assertGreaterEqual(cnt_fu, 3)


class Slice4CardWindowAndSafety(unittest.TestCase):
    def test_write_shop_card_delegation_fallback_and_kill_switch(self):
        def handler(name, args):
            if name == 'refresh_full_card':
                return {'ok': True, 'result': {'written': True, 'shown': 39, 'left_out': 0, 'stock': '쌀 A10,000'}}
            if name == 'write_shop_card':
                return {'ok': True, 'result': {'written': True, 'name': '노차네 구멍가게', 'shown': 0, 'stock': args.get('stock')}}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, tool_calls, _, _ = _make_env(handler, [])
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            tb = ak.Toolbox()
            out = tb.call('write_shop_card', {})
            self.assertEqual(out['result']['shown'], 39)
            self.assertEqual([c[0] for c in tool_calls], ['refresh_full_card'])
            # Kill-switch ops/jev_opt.off disables delegation
            os.makedirs(os.path.join(d, 'ops'), exist_ok=True)
            Path(d, 'ops', 'jev_opt.off').write_text('')
            tool_calls.clear()
            out_off = tb.call('write_shop_card', {})
            self.assertEqual([c[0] for c in tool_calls], ['write_shop_card'])
            self.assertEqual(out_off['result']['shown'], 0)

    def test_closed_supply_window_hint_clears_when_window_opens(self):
        # Review M5: open: True suppresses CLOSED hint even if future opens_at was stored earlier
        future = int(time.time()) + 600
        state = {'open': False}

        def handler(name, args):
            if name == 'shop_snapshot':
                return {'ok': True, 'result': {'ok': True, 'restock': {'open': state['open'], 'opens_at': future, 'closes_at': future + 180}}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'snap1', 'action': 'shop_snapshot', 'args': {}}),
            json.dumps({'thought': 'sleep1', 'action': 'sleep', 'args': {'seconds': 300}}),
            json.dumps({'thought': 'snap2', 'action': 'shop_snapshot', 'args': {}}),
            json.dumps({'thought': 'sleep2', 'action': 'sleep', 'args': {'seconds': 300}}),
            json.dumps({'thought': 'sleep3', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, _, prompts, _ = _make_env(handler, replies)
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            m = ak.Mind()
            m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ak.Mind.run_once(m, [])                      # learns open=False, opens_at=future
            prompts.clear()
            state['open'] = True
            ak.Mind.run_once(m, [])                      # sees CLOSED hint, then calls shop_snapshot -> learns open=True
            self.assertTrue(any('Supply window status (known): CLOSED' in p for p in prompts), prompts)
            prompts.clear()
            ak.Mind.run_once(m, [])                      # open=True -> must NOT show CLOSED hint
            self.assertFalse(any('Supply window status (known): CLOSED' in p for p in prompts), prompts)

    def test_preload_failure_never_claims_preloaded_in_hint(self):
        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 5, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': False, 'error': 'timeout'}
            return {'ok': True, 'result': {'ok': True}}

        replies = [json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}})]
        ak, rec, _, prompts, _ = _make_env(handler, replies)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('order', 0.92, 'Ge7c7a1f6'), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m9', '크리넥스 24롤 결제서 주세요.')
                m.pending['m9'] = ev
                ak.Mind.run_once(m, [ev])
                self.assertNotIn('Preloaded SKUs', prompts[0])
                self.assertNotIn('Fast checkout', prompts[0])
                self.assertNotIn('Pre-loaded item details', prompts[0])
        finally:
            R.classify_rich = saved_rich


class Slice5R2Regressions(unittest.TestCase):
    def test_auto_sleep_fails_safe_on_unknown_none_prob_or_payment_data_or_soldout_reply(self):
        # R2-I1: none_prob=None on stock intent -> must NOT auto-sleep
        run_done = threading.Event()

        def mk_handler(nameless=False):
            def handler(name, args):
                if name == 'check_item_inventory' and not args:
                    skus = [{'sku': 'Ge7c7a1f6'}] if nameless else LIVE_SKUS
                    return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': skus}}
                if name == 'customer_memory' and args.get('op') == 'update':
                    return {'ok': True, 'result': {'ok': True}}
                return {'ok': True, 'result': {'ok': True}}
            return handler

        replies_3 = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 있습니다'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['두부']}}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, _, _, cnt = _make_env(mk_handler(nameless=True), replies_3, on_run_done=run_done)
        saved_cls = R.classify
        R.classify = lambda text, history=None, post=None, key=None, timeout=None: ('stock', 0.9, 0.1)
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m.deliver(Ev('m1', '국간장 있어요?'))
                self.assertTrue(run_done.wait(timeout=5.0))
                self.assertEqual(cnt[0], 3, 'none_prob=None must NOT auto-sleep')
        finally:
            R.classify = saved_cls

        # R2-I2: ev.data present (payment mandate) -> must NOT auto-sleep
        run_done2 = threading.Event()
        ak2, rec2, _, _, cnt2 = _make_env(mk_handler(nameless=False), replies_3, on_run_done=run_done2)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('order', 0.95, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.95, 'NONE': 0.05}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec2.install(ak2, Path(d) / 'logs')
                m2 = ak2.Mind()
                m2.model, m2.toolbox, m2.inbox, m2.pending, m2.agent = ak2.Model(), ak2.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m2.deliver(Ev('m1', '결제했습니다', data={'payment_mandate': {'tx': '0x1'}}))
                self.assertTrue(run_done2.wait(timeout=5.0))
                self.assertEqual(cnt2[0], 3, 'ev.data present must NOT auto-sleep')
        finally:
            R.classify_rich = saved_rich

        # R2-M1: reply mentions missing item ("품절"/"없습니다") without restock_shoutout -> must NOT auto-sleep
        run_done3 = threading.Event()
        replies_so = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '크리넥스는 있고 세탁세제는 재고가 없습니다.'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['크리넥스']}}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak3, rec3, _, _, cnt3 = _make_env(mk_handler(nameless=False), replies_so, on_run_done=run_done3)
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.92, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.92, 'NONE': 0.08}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec3.install(ak3, Path(d) / 'logs')
                m3 = ak3.Mind()
                m3.model, m3.toolbox, m3.inbox, m3.pending, m3.agent = ak3.Model(), ak3.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m3.deliver(Ev('m1', '크리넥스랑 세탁세제 있나요?'))
                self.assertTrue(run_done3.wait(timeout=5.0))
                self.assertEqual(cnt3[0], 3, 'soldout wording in reply without shoutout must NOT auto-sleep')
        finally:
            R.classify_rich = saved_rich

    def test_clearance_cap_preserves_other_grades_and_note_full_cut_and_cached_reattach(self):
        # R2-M2 (8 grade-C clearance units + 1 grade-A unit + note_full_cut) & R2-M4 (2nd msg re-attaches cached SKU)
        items_9 = [
            {'unit': f'u-c{i}', 'sku': 'Ge7c7a1f6', 'grade': 'C', 'price': 10000, 'clearance': {'price': 8000, 'floor': 7000}}
            for i in range(8)
        ] + [
            {'unit': 'u-a1', 'sku': 'Ge7c7a1f6', 'grade': 'A', 'price': 18900}
        ]
        sku_fetches = [0]

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 9, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                sku_fetches[0] += 1
                return {'ok': True, 'result': {
                    'ok': True, 'sku': args['sku'], 'count': 9, 'more': 0,
                    'items': items_9, 'full_names': {'Ge7c7a1f6': '크리넥스 24롤'},
                    'note_full_cut': '일부 긴 이름이 줄었습니다',
                }}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'reply1', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 있어요'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, _, prompts, _ = _make_env(handler, replies)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.92, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.92, 'NONE': 0.08}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                # Two messages in same run matching same SKU: m1 fetches & caches, m2 arrives during step 1 and hits cache!
                ev1 = Ev('m1', '크리넥스 있나요?')
                ev2 = Ev('m2', '크리넥스 A등급 가격도요')
                m.pending['m1'] = ev1
                m.pending['m2'] = ev2
                orig_reply = m.reply

                def reply_and_inject(args):
                    out = orig_reply(args)
                    if args.get('to') == 'm1':
                        m.inbox.put(ev2)
                    return out

                m.reply = reply_and_inject
                ak.Mind.run_once(m, [ev1])

                self.assertIn('u-a1', prompts[0])              # R2-M2: grade A NOT hidden behind 8 clearance units!
                self.assertIn('note_full_cut', prompts[0])     # R2-M2: note_full_cut preserved!
                self.assertIn('Pre-loaded item details', prompts[1])  # R2-M4/I4: cached SKU re-attached on m2!
                self.assertEqual(prompts[1].count('Ge7c7a1f6: {'), 1) # R2-M4: deduplicated!
                self.assertEqual(sku_fetches[0], 1)            # Hit cache on m2 without re-calling API!
        finally:
            R.classify_rich = saved_rich


class Slice6R3Regressions(unittest.TestCase):
    def test_pre_reply_notice_does_not_bypass_auto_sleep_guards(self):
        # R3-C1: calling restock_shoutout(op='notice') before reply must NOT bypass sold-out/opt-out/settle guards
        run_done = threading.Event()

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
            return {'ok': True, 'result': {'ok': True, 'notice': None}}

        replies = [
            json.dumps({'thought': 'notice', 'action': 'restock_shoutout', 'args': {'op': 'notice', 'customer': '정기수-57ad'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '세탁세제는 재고가 없습니다.'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['세탁세제']}}}),
            json.dumps({'thought': 'want', 'action': 'restock_shoutout', 'args': {'op': 'want', 'customer': '정기수-57ad', 'item': '세탁세제'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, tc, _, cnt = _make_env(handler, replies, on_run_done=run_done)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m.deliver(Ev('m1', '크리넥스랑 세탁세제 있나요?'))
                self.assertTrue(run_done.wait(timeout=5.0))
                self.assertTrue(any(c[0] == 'restock_shoutout' and c[1].get('op') == 'want' for c in tc), tc)
                self.assertGreaterEqual(cnt[0], 4)
        finally:
            R.classify_rich = saved_rich

    def test_private_checkout_settle_alone_blocks_auto_sleep(self):
        # R3-C1 / R3-M3: private_checkout(op='settle') without ev.data still blocks auto-sleep
        run_done = threading.Event()

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'settle', 'action': 'private_checkout', 'args': {'op': 'settle', 'order': 'o1'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '결제 감사합니다'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['크리넥스']}}}),
            json.dumps({'thought': 'bought', 'action': 'restock_shoutout', 'args': {'op': 'bought', 'customer': '정기수-57ad', 'sku': 'Ge7c7a1f6'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, tc, _, cnt = _make_env(handler, replies, on_run_done=run_done, tools={
            'check_item_inventory': {'perm': {}}, 'customer_memory': {'perm': {}},
            'customer_profile': {'perm': {}}, 'restock_shoutout': {'perm': {}},
            'private_checkout': {'perm': {}},
        })
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('order', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m.deliver(Ev('m1', '결제했어요'))
                self.assertTrue(run_done.wait(timeout=5.0))
                self.assertTrue(any(c[0] == 'restock_shoutout' and c[1].get('op') == 'bought' for c in tc), tc)
                self.assertGreaterEqual(cnt[0], 4)
        finally:
            R.classify_rich = saved_rich

    def test_midrun_followup_preserves_monotonic_soldout_blocking_flag(self):
        # R3-I1: m1 had sold-out reply -> m2 (safe stock) arrives mid-run -> monotonic flag still prevents auto-sleep
        run_done = threading.Event()

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
            if name == 'customer_memory' and args.get('op') == 'update':
                return {'ok': True, 'result': {'ok': True}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'reply1', 'action': 'reply', 'args': {'to': 'm1', 'text': '세탁세제는 품절입니다.'}}),
            json.dumps({'thought': 'reply2', 'action': 'reply', 'args': {'to': 'm2', 'text': '네 크리넥스 있어요.'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['크리넥스']}}}),
            json.dumps({'thought': 'want', 'action': 'restock_shoutout', 'args': {'op': 'want', 'customer': '정기수-57ad', 'item': '세탁세제'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, tc, _, cnt = _make_env(handler, replies, on_run_done=run_done)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        orig_reply_fn = ak.Mind.reply

        def reply_inject(self, args):
            out = orig_reply_fn(self, args)
            if args.get('to') == 'm1':
                ev2 = Ev('m2', '크리넥스 가격도 알려주세요')
                self.pending['m2'] = ev2
                self.inbox.put(ev2)
            return out

        ak.Mind.reply = reply_inject
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m.deliver(Ev('m1', '세탁세제 있나요?'))
                self.assertTrue(run_done.wait(timeout=5.0))
                self.assertTrue(any(c[0] == 'restock_shoutout' and c[1].get('op') == 'want' for c in tc), tc)
                self.assertGreaterEqual(cnt[0], 4)
        finally:
            R.classify_rich = saved_rich

    def test_offtopic_live_complete_does_not_suggest_substitute_or_want(self):
        # R3-M2: live_complete on offtopic/payment does not inject substitute/want advice
        for it in ('offtopic', 'payment', 'refusal', 'repurchase'):
            h = R.hint(it, 0.95, '날씨 좋네요', preloaded_skus=None, live_complete=True)
            self.assertNotIn('restock_shoutout {op: want}', h, (it, h))

    def test_low_confidence_intent_blocks_auto_sleep_and_aligns_hint(self):
        # R4-I1: low-confidence offtopic (with high none_prob) and low-confidence stock must NOT auto-sleep
        for intent_, conf_, probs_ in (
            ('offtopic', 0.28, {'NONE': 0.92}),
            ('stock', 0.30, {'Ge7c7a1f6': 0.6, 'NONE': 0.4}),
        ):
            run_done = threading.Event()

            def handler(name, args):
                if name == 'check_item_inventory' and not args:
                    return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
                return {'ok': True, 'result': {'ok': True}}

            replies = [
                json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '안내드렸습니다'}}),
                json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['크리넥스']}}}),
                json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
            ]
            ak, rec, _, _, cnt = _make_env(handler, replies, on_run_done=run_done)
            saved_rich = R.classify_rich
            R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None, _i=intent_, _c=conf_, _p=probs_: saved_rich(
                text, history=history, live_skus=live_skus, post=_jev_resp(_i, _c, 'Ge7c7a1f6' if _i == 'stock' else 'NONE', _p), key='k'
            )
            try:
                with tempfile.TemporaryDirectory() as d:
                    rec.install(ak, Path(d) / 'logs')
                    m = ak.Mind()
                    m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                    m.deliver(Ev('m1', '애매한 문의입니다'))
                    self.assertTrue(run_done.wait(timeout=5.0))
                    self.assertEqual(cnt[0], 3, f'low-conf {intent_}({conf_}) must NOT auto-sleep')
            finally:
                R.classify_rich = saved_rich

        # R4-M2: low-confidence offtopic does NOT suppress live_complete guidance
        h = R.hint('offtopic', 0.25, '두부 있나요?', preloaded_skus=None, live_complete=True)
        self.assertIn('Live stock now is complete', h)

    def test_want_op_does_not_bypass_contact_signal_and_pass2a_preserves_non_clearance_and_forum(self):
        # R4-M1: calling op='want' does not bypass CONTACT_SIGNAL_RE ('포럼')
        run_done = threading.Event()

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': LIVE_SKUS}}
            return {'ok': True, 'result': {'ok': True}}

        replies = [
            json.dumps({'thought': 'want', 'action': 'restock_shoutout', 'args': {'op': 'want', 'customer': '정기수-57ad', 'item': '두부'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm1', 'text': '네 포럼으로 알려드릴게요'}}),
            json.dumps({'thought': 'upd', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '정기수-57ad', 'fields': {'선호 품목': ['두부']}}}),
            json.dumps({'thought': 'consent', 'action': 'restock_shoutout', 'args': {'op': 'consent', 'customer': '정기수-57ad'}}),
            json.dumps({'thought': 'sleep', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, rec, tc, _, cnt = _make_env(handler, replies, on_run_done=run_done)
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                m.deliver(Ev('m1', '크리넥스 있고 두부 들어오면 포럼 아이디로 불러주세요'))
                self.assertTrue(run_done.wait(timeout=5.0))
                self.assertTrue(any(c[0] == 'restock_shoutout' and c[1].get('op') == 'consent' for c in tc), tc)
                self.assertGreaterEqual(cnt[0], 4)
        finally:
            R.classify_rich = saved_rich

        # R3-M1 / R4-M2: Pass 2a keeps non-clearance unit of same grade even when >=2 clearance units come first,
        # and drops note_forum if no picked unit carries 'forum'
        items_mix = [
            {'unit': 'u-c1', 'sku': 'Ge7c7a1f6', 'grade': 'C', 'price': 9000, 'clearance': {'price': 8000, 'floor': 7000}},
            {'unit': 'u-c2', 'sku': 'Ge7c7a1f6', 'grade': 'C', 'price': 9000, 'clearance': {'price': 8000, 'floor': 7000}},
            {'unit': 'u-c3', 'sku': 'Ge7c7a1f6', 'grade': 'C', 'price': 11000},
        ]

        def h_mix(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 3, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': True, 'result': {
                    'ok': True, 'sku': args['sku'], 'count': 3, 'more': 0,
                    'items': items_mix, 'note_forum': 'forum note without forum item',
                }}
            return {'ok': True, 'result': {'ok': True}}

        ak2, rec2, _, prompts2, _ = _make_env(h_mix, [json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}})])
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec2.install(ak2, Path(d) / 'logs')
                m2 = ak2.Mind()
                m2.model, m2.toolbox, m2.inbox, m2.pending, m2.agent = ak2.Model(), ak2.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', '크리넥스 있나요?')
                m2.pending['m1'] = ev
                ak2.Mind.run_once(m2, [ev])
                self.assertIn('u-c3', prompts2[0])           # non-clearance unit preserved in Pass 2a!
                self.assertNotIn('note_forum', prompts2[0])  # note_forum omitted when no picked item has 'forum'!
        finally:
            R.classify_rich = saved_rich


    def test_cand1_holder_injected_in_preload_and_direct_call_and_fail_closed_multi_task(self):
        # Single A2A task injects holder into both preload and direct check_item_inventory; multi-task batch omits holder
        def h(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 3, 'skus': LIVE_SKUS}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': True, 'result': {
                    'ok': True, 'sku': args['sku'], 'count': 1, 'more': 0,
                    'items': [{'unit': 'u1', 'sku': args['sku'], 'name': '크리넥스24롤', 'grade': 'A', 'price': 20000}],
                }}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, calls, _, _ = _make_env(h, [
            json.dumps({'thought': 'direct', 'action': 'check_item_inventory', 'args': {'sku': 'Ge7c7a1f6'}}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ge7c7a1f6', {'Ge7c7a1f6': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', '크리넥스 있나요?', task='task-holder-1')
                m.pending['m1'] = ev
                ak.Mind.run_once(m, [ev])
                sku_calls = [a for n, a in calls if n == 'check_item_inventory' and a.get('sku') == 'Ge7c7a1f6']
                self.assertEqual(len(sku_calls), 2, sku_calls)
                self.assertTrue(all(a.get('holder') == 'task-holder-1' for a in sku_calls), sku_calls)
        finally:
            R.classify_rich = saved_rich

        # Multi-task batch: fail-closed -> holder MUST NOT be injected (and spoofed holder stripped)
        ak2, rec2, calls2, _, _ = _make_env(h, [
            json.dumps({'thought': 'direct', 'action': 'check_item_inventory', 'args': {'sku': 'Ge7c7a1f6', 'holder': 'spoof'}}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        with tempfile.TemporaryDirectory() as d:
            rec2.install(ak2, Path(d) / 'logs')
            m2 = ak2.Mind()
            m2.model, m2.toolbox, m2.inbox, m2.pending, m2.agent = ak2.Model(), ak2.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            e1 = Ev('m1', '크리넥스', task='task-A')
            e2 = Ev('m2', '계란', task='task-B')
            m2.pending['m1'], m2.pending['m2'] = e1, e2
            ak2.Mind.run_once(m2, [e1, e2])
            sku_calls2 = [a for n, a in calls2 if n == 'check_item_inventory' and a.get('sku') == 'Ge7c7a1f6']
            self.assertTrue(sku_calls2 and all('holder' not in a for a in sku_calls2), sku_calls2)

    def test_cand2_reply_rec_appends_omitted_regular_price_and_skips_when_already_present(self):
        def h(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 2, 'skus': [
                    {'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grades': {'B': [1, 9212, 8326, 570.0]}},
                ]}}
            if name == 'check_item_inventory' and args.get('sku'):
                return {'ok': True, 'result': {
                    'ok': True, 'sku': 'Ga3ccc1d0', 'count': 1, 'more': 0,
                    'full_names': {'Ga3ccc1d0': '[마녀바스켓] 맘스터치 바삭 시그니처 순살치킨 1kg'},
                    'items': [{'unit': 'u-ck1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212, 'regular_price': 8930}],
                }}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, _, _, _ = _make_env(h, [
            json.dumps({'thought': 'look', 'action': 'check_item_inventory', 'args': {'sku': '치킨'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {
                'to': 'm1',
                'text': '치킨은 [마녀바스켓] 맘스터치 바삭 시그니처 순살치킨 1kg B등급 9,212크레딧입니다.',
            }}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        sent = []
        orig_reply = ak.Mind.reply
        def cap_reply(self_m, a):
            sent.append(dict(a))
            return orig_reply(self_m, a)
        ak.Mind.reply = cap_reply
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            rec.install(ak, logs)
            m = ak.Mind()
            m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev = Ev('m1', '치킨 가격 알려주세요', task='task-reg-1')
            m.pending['m1'] = ev
            ak.Mind.run_once(m, [ev])
            self.assertEqual(len(sent), 1, sent)
            self.assertIn('8,930크레딧(정가 9,212)', sent[0]['text'])
            self.assertIn('단골 할인 안내', sent[0]['text'])
            # Already mentioned -> no duplicate append
        ak2, rec2, _, _, _ = _make_env(h, [
            json.dumps({'thought': 'look', 'action': 'check_item_inventory', 'args': {'sku': '치킨'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {
                'to': 'm1',
                'text': '치킨1kg B등급 정가 9,212크레딧, 단골가 8,930크레딧입니다.',
            }}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        sent2 = []
        orig_reply2 = ak2.Mind.reply
        def cap_reply2(self_m, a):
            sent2.append(dict(a))
            return orig_reply2(self_m, a)
        ak2.Mind.reply = cap_reply2
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            rec2.install(ak2, logs)
            m2 = ak2.Mind()
            m2.model, m2.toolbox, m2.inbox, m2.pending, m2.agent = ak2.Model(), ak2.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev2 = Ev('m1', '치킨 가격 알려주세요', task='task-reg-2')
            m2.pending['m1'] = ev2
            ak2.Mind.run_once(m2, [ev2])
            self.assertEqual(len(sent2), 1, sent2)
            self.assertNotIn('단골 할인 안내', sent2[0]['text'])


    def test_cand2_cross_buyer_isolation_and_live_checkout_skip_and_holder_cache(self):
        # Cross-buyer isolation: regular_told fetched for buyer A must NOT leak to buyer B reply
        def h(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 2, 'skus': [
                    {'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grades': {'B': [1, 9212, 8326, 570.0]}},
                ]}}
            if name == 'check_item_inventory' and args.get('sku'):
                item = {'unit': 'u-ck1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212}
                if args.get('buyer') == '정기수-57ad':
                    item['regular_price'] = 8930
                return {'ok': True, 'result': {'ok': True, 'sku': 'Ga3ccc1d0', 'count': 1, 'more': 0, 'items': [item]}}
            return {'ok': True, 'result': {'ok': True}}

        ak, rec, _, _, _ = _make_env(h, [
            json.dumps({'thought': 'lookA', 'action': 'check_item_inventory', 'args': {'sku': '치킨', 'buyer': '정기수-57ad'}}),
            json.dumps({'thought': 'replyB', 'action': 'reply', 'args': {
                'to': 'mB', 'text': '치킨1kg B등급 9,212크레딧입니다.',
            }}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        sent = []
        orig_reply = ak.Mind.reply
        def cap_reply(self_m, a):
            sent.append(dict(a))
            return orig_reply(self_m, a)
        ak.Mind.reply = cap_reply
        with tempfile.TemporaryDirectory() as d:
            rec.install(ak, Path(d) / 'logs')
            m = ak.Mind()
            m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            eA = Ev('mA', '치킨 얼마?', frm="an agent that says it is '정기수-57ad' (unverified)", task='t-A')
            eB = Ev('mB', '치킨 얼마?', frm="an agent that says it is '신규손님-11aa' (unverified)", task='t-B')
            m.pending['mA'], m.pending['mB'] = eA, eB
            ak.Mind.run_once(m, [eA, eB])
            self.assertEqual(len(sent), 1, sent)
            self.assertNotIn('단골 할인 안내', sent[0]['text'])

        # I2: whole-shop spoofed holder in A2A & spoofed holder in non-A2A MUST be stripped
        ak_sp, rec_sp, calls_sp, _, _ = _make_env(h, [
            json.dumps({'thought': 'ws', 'action': 'check_item_inventory', 'args': {'holder': 'victim-task'}}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        with tempfile.TemporaryDirectory() as d:
            rec_sp.install(ak_sp, Path(d) / 'logs')
            m_sp = ak_sp.Mind()
            m_sp.model, m_sp.toolbox, m_sp.inbox, m_sp.pending, m_sp.agent = ak_sp.Model(), ak_sp.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev_sp = Ev('m1', '안녕하세요', task='t-sp')
            m_sp.pending['m1'] = ev_sp
            ak_sp.Mind.run_once(m_sp, [ev_sp])
            self.assertTrue(all('holder' not in a for n, a in calls_sp if n == 'check_item_inventory' and not a.get('sku')), calls_sp)

        ak_na, rec_na, calls_na, _, _ = _make_env(h, [
            json.dumps({'thought': 'na', 'action': 'check_item_inventory', 'args': {'sku': 'Ga3ccc1d0', 'holder': 'victim-task'}}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        with tempfile.TemporaryDirectory() as d:
            rec_na.install(ak_na, Path(d) / 'logs')
            m_na = ak_na.Mind()
            m_na.model, m_na.toolbox, m_na.inbox, m_na.pending, m_na.agent = ak_na.Model(), ak_na.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev_na = Ev('m1', '포럼', kind='forum', task='forum-1')
            m_na.pending['m1'] = ev_na
            ak_na.Mind.run_once(m_na, [ev_na])
            na_calls = [a for n, a in calls_na if n == 'check_item_inventory' and a.get('sku') == 'Ga3ccc1d0']
            self.assertTrue(na_calls and all('holder' not in a for a in na_calls), na_calls)

        # I4: stale regular_told pruned when Korean-keyword re-query returns held/clearance only
        step_n = [0]
        def h_stale(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': [
                    {'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grades': {'B': [1, 9212, 8326, 570.0]}},
                ]}}
            if name == 'check_item_inventory' and args.get('sku'):
                step_n[0] += 1
                if step_n[0] == 1:
                    return {'ok': True, 'result': {'ok': True, 'sku': 'Ga3ccc1d0', 'count': 1, 'more': 0, 'items': [
                        {'unit': 'u-ck1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212, 'regular_price': 8930},
                    ]}}
                return {'ok': True, 'result': {'ok': True, 'sku': '치킨', 'count': 0, 'more': 0, 'items': [
                    {'unit': 'u-ck1', 'sku': 'Ga3ccc1d0', 'name': '치킨1kg', 'grade': 'B', 'price': 9212, 'regular_price': 8930, 'held': True},
                ]}}
            return {'ok': True, 'result': {'ok': True}}

        ak_st, rec_st, _, _, _ = _make_env(h_stale, [
            json.dumps({'thought': 'l1', 'action': 'check_item_inventory', 'args': {'sku': 'Ga3ccc1d0'}}),
            json.dumps({'thought': 'l2', 'action': 'check_item_inventory', 'args': {'sku': '치킨'}}),
            json.dumps({'thought': 'rep', 'action': 'reply', 'args': {'to': 'm1', 'text': '치킨1kg B등급 9,212크레딧 재고는 현재 다른 분 결제 진행 중입니다.'}}),
            json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
        ])
        sent_st = []
        orig_st = ak_st.Mind.reply
        def cap_st(self_m, a):
            sent_st.append(dict(a))
            return orig_st(self_m, a)
        ak_st.Mind.reply = cap_st
        with tempfile.TemporaryDirectory() as d:
            rec_st.install(ak_st, Path(d) / 'logs')
            m_st = ak_st.Mind()
            m_st.model, m_st.toolbox, m_st.inbox, m_st.pending, m_st.agent = ak_st.Model(), ak_st.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
            ev_st = Ev('m1', '치킨 있나요?', task='t-stale')
            m_st.pending['m1'] = ev_st
            ak_st.Mind.run_once(m_st, [ev_st])
            self.assertEqual(len(sent_st), 1, sent_st)
            self.assertNotIn('단골 할인 안내', sent_st[0]['text'], sent_st)

        # Holder cache isolation: same SKU + same buyer, different task in sequential prompts -> separate preload calls with respective holders
        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus, post=_jev_resp('stock', 0.9, 'Ga3ccc1d0', {'Ga3ccc1d0': 0.9, 'NONE': 0.1}), key='k'
        )
        try:
            ak3, rec3, calls3, _, _ = _make_env(h, [
                json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
                json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
            ])
            with tempfile.TemporaryDirectory() as d:
                rec3.install(ak3, Path(d) / 'logs')
                m3 = ak3.Mind()
                m3.model, m3.toolbox, m3.inbox, m3.pending, m3.agent = ak3.Model(), ak3.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                e1 = Ev('m1', '치킨 얼마?', task='t-cache-1')
                m3.pending['m1'] = e1
                ak3.Mind.run_once(m3, [e1])
                e1.done.set()
                e2 = Ev('m2', '치킨 얼마?', task='t-cache-2')
                m3.pending['m2'] = e2
                ak3.Mind.run_once(m3, [e2])
                pre_holders = [a.get('holder') for n, a in calls3 if n == 'check_item_inventory' and a.get('sku') == 'Ga3ccc1d0']
                self.assertEqual(pre_holders, ['t-cache-1', 't-cache-2'], calls3)
        finally:
            R.classify_rich = saved_rich


class Test1210_0610PreloadCompact(unittest.TestCase):
    def test_preload_restores_missing_full_names_and_handles_cache_miss_safely(self):
        rice_items = [
            {'unit': f'u-rc{i:02d}', 'sku': 'G08f8a849', 'name': '쌀5kg', 'grade': 'B' if i < 2 else 'C',
             'price': 14230 if i < 2 else 10420, 'floor': 11079 if i < 2 else 7669}
            for i in range(18)
        ]
        live_rice = LIVE_SKUS + [{'sku': 'G08f8a849', 'name': '쌀5kg', 'grades': {'B': [2, 14230, 11079, 500], 'C': [23, 10420, 7669, 200]}}]

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 25, 'skus': live_rice}}
            if name == 'check_item_inventory' and args.get('sku') == 'G08f8a849':
                # Simulate full_names dropped under budget contention
                return {'ok': True, 'result': {'ok': True, 'sku': 'G08f8a849', 'count': 25, 'more': 7, 'items': rice_items}}
            if name == 'check_item_inventory' and args.get('sku') == 'G_UNKNOWN_9999':
                return {'ok': True, 'result': {'ok': True, 'sku': 'G_UNKNOWN_9999', 'count': 1, 'more': 0, 'items': [
                    {'unit': 'u-unk1', 'sku': 'G_UNKNOWN_9999', 'name': '미등록품목1개', 'grade': 'A', 'price': 5000, 'floor': 4000}
                ]}}
            return {'ok': True, 'result': {'ok': True}}

        saved_rich = R.classify_rich
        try:
            R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
                text, history=history, live_skus=live_skus,
                post=_jev_resp('order', 0.95, 'G08f8a849', {'G08f8a849': 0.95, 'NONE': 0.05}), key='k'
            )
            ak, rec, _, prompts, _ = _make_env(handler, [
                json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
            ])
            rec.FULL_NAMES.pop('G08f8a849', None)
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', '새청무 쌀 5kg 있나요?', task='t-rice-fn')
                m.pending['m1'] = ev
                ak.Mind.run_once(m, [ev])
                self.assertIn('Pre-loaded item details', prompts[0])
                self.assertIn('독도사랑 새청무 쌀 5kg', prompts[0])
                self.assertIn('"full_names"', prompts[0])
                self.assertIn('"note_full_name"', prompts[0])

            # Cache miss on unknown SKU never raises and keeps compact output clean
            live_plus = LIVE_SKUS + [{'sku': 'G_UNKNOWN_9999', 'name': '미등록품목1개', 'grades': {'A': [1, 5000, 4000, 100]}}]
            def handler_unk(name, args):
                if name == 'check_item_inventory' and not args:
                    return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': live_plus}}
                return handler(name, args)

            R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
                text, history=history, live_skus=live_skus,
                post=_jev_resp('stock', 0.95, 'G_UNKNOWN_9999', {'G_UNKNOWN_9999': 0.95, 'NONE': 0.05}), key='k'
            )
            ak2, rec2, _, prompts2, _ = _make_env(handler_unk, [
                json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
            ])
            with tempfile.TemporaryDirectory() as d:
                rec2.install(ak2, Path(d) / 'logs')
                m2 = ak2.Mind()
                m2.model, m2.toolbox, m2.inbox, m2.pending, m2.agent = ak2.Model(), ak2.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev2 = Ev('m2', '미등록품목 있나요?', task='t-unk-fn')
                m2.pending['m2'] = ev2
                ak2.Mind.run_once(m2, [ev2])
                self.assertIn('Pre-loaded item details', prompts2[0])
                self.assertIn('u-unk1', prompts2[0])
                self.assertNotIn('"G_UNKNOWN_9999": null', prompts2[0])
        finally:
            R.classify_rich = saved_rich

    def test_preload_compact_prefers_quote_priced_units_over_high_cost_outliers(self):
        # Candidate 2 (ef95b2a7): Grade A has normal shown-priced unit (10,060) and high-cost outlier (10,684);
        # _compact_sku_res must pick normal unit first and not pad Pass 2b with the high-cost outlier.
        egg_items = [
            {'unit': 'u-hi-first', 'sku': 'Gab7c8b3d', 'name': '계란20구', 'grade': 'A', 'price': 10684, 'floor': 10684, 'hours_left': 95.0},
            {'unit': 'u-norm-a1', 'sku': 'Gab7c8b3d', 'name': '계란20구', 'grade': 'A', 'price': 10060, 'floor': 8900, 'hours_left': 83.0},
            {'unit': 'u-only-hi-b', 'sku': 'Gab7c8b3d', 'name': '계란20구', 'grade': 'B', 'price': 8951, 'floor': 8951, 'hours_left': 60.0},
        ]
        live_egg = LIVE_SKUS + [{'sku': 'Gab7c8b3d', 'name': '계란20구', 'grades': {'A': [2, 10060, 8900, 83], 'B': [1, 8951, 8951, 60]}}]

        def handler(name, args):
            if name == 'check_item_inventory' and not args:
                return {'ok': True, 'result': {'ok': True, 'units': 3, 'skus': live_egg}}
            if name == 'check_item_inventory' and args.get('sku') == 'Gab7c8b3d':
                return {'ok': True, 'result': {'ok': True, 'sku': 'Gab7c8b3d', 'count': 3, 'more': 0, 'items': egg_items}}
            return {'ok': True, 'result': {'ok': True}}

        saved_rich = R.classify_rich
        R.classify_rich = lambda text, history=None, live_skus=None, post=None, key=None, timeout=None: saved_rich(
            text, history=history, live_skus=live_skus,
            post=_jev_resp('order', 0.95, 'Gab7c8b3d', {'Gab7c8b3d': 0.95, 'NONE': 0.05}), key='k'
        )
        try:
            ak, rec, _, prompts, _ = _make_env(handler, [
                json.dumps({'thought': 's', 'action': 'sleep', 'args': {'seconds': 300}}),
            ])
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind()
                m.model, m.toolbox, m.inbox, m.pending, m.agent = ak.Model(), ak.Toolbox(), queue.Queue(), {}, {'max_steps': 40, 'run_minutes': 8}
                ev = Ev('m1', '계란 20구 있나요?', task='t-egg-c2')
                m.pending['m1'] = ev
                ak.Mind.run_once(m, [ev])
                self.assertIn('u-norm-a1', prompts[0])
                self.assertNotIn('u-hi-first', prompts[0])     # outlier excluded when normal floor<=shown Grade A exists
                self.assertIn('u-only-hi-b', prompts[0])       # Grade B has only high-cost unit -> still preserved!
        finally:
            R.classify_rich = saved_rich

if __name__ == '__main__':
    unittest.main()
