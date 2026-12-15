"""TDD tests for AX Round 4 lossless cost optimizations:
1. Static/dynamic prompt split for OpenAI/OpenRouter Prompt Caching (immutable system prefix + counter normalization)
2. OpenRouter provider pinning (OpenAI preferred with fallback) + llm-usage.jsonl logging (no secrets)
3. Safe auto-sleep expansion on follow-up / post-memory replies (preserving new-customer memory updates & safety guards)
4. Unchanged live-stock deduplication within the same run + recent card-refresh hint when supply window is closed.
"""
import io
import json
import queue
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import agent_kit_records as rec  # noqa: E402
import tool_router as R  # noqa: E402


class _Ev:
    def __init__(self, mid, text, frm="an agent that says it is '김철수-1234' (unverified: anyone can claim a name), over A2A",
                 kind='a2a', task='t-1', history=None, data=None):
        self.id = mid
        self.text = text
        self.frm = frm
        self.kind = kind
        self.task = task
        self.history = list(history or [])
        self.data = data
        self.done = threading.Event()
        self.answer = None
        self.at = time.time()

    def view(self):
        v = {'id': self.id, 'from': self.frm, 'text': self.text}
        if self.history:
            v['earlier_in_this_conversation'] = self.history[-8:]
        if self.task:
            v['task_id'] = self.task
        return v


class TestPromptCacheSplit(unittest.TestCase):
    def _sample_messages(self, ts_str, used_n, msg_text, extra_dyn=''):
        sys_msg = "You are an autonomous agent.\n\nAnswer each turn with one JSON object."
        user_msg = (
            "You are nocha12, one agent with these market roles: {\"shop\": {\"wallet\": \"0x1\"}}.\n\n"
            f"Market: https://market.ourolabs.ai. Time now: {ts_str}.\n\n"
            "Your goal: 첫째 문단 규칙입니다.\n\n둘째 문단 규칙입니다.\n\n"
            "Your personality: 친절합니다.\n\n"
            "The market's entities (read their cards, then build the tools you need):\n{\"entities\": []}\n\n"
            "Your tools:\n"
            f"- check_item_inventory (v27, used {used_n}, failed 2): 재고 확인\n"
            f"- private_checkout (v25, used {used_n + 5}, failed 0): 결제서\n\n"
            "Your notes:\n고정 메모 1\n\n고정 메모 2\n\n"
            f"Messages waiting for you (answer with reply):\n[{{\"id\": \"m1\", \"text\": \"{msg_text}\"}}]"
            + extra_dyn
        )
        return [{'role': 'system', 'content': sys_msg}, {'role': 'user', 'content': user_msg}]

    def test_split_produces_byte_identical_system_prefix_across_episodes(self):
        m1 = self._sample_messages('2026-12-05 08:10:01 KST (1796425801)', 100, '배추김치 있나요?',
                                   '\n\nLive stock now (08:10:01, check_item_inventory; refreshed every 20 s): {"ok": true}')
        m2 = self._sample_messages('2026-12-05 08:14:55 KST (1796426095)', 142, '둥굴레차 얼마예요?',
                                   '\n\nLive stock now (08:14:55, check_item_inventory; refreshed every 20 s): {"ok": true}')
        orig_m1_u = m1[1]['content']
        s1 = rec.split_static_for_cache(m1)
        s2 = rec.split_static_for_cache(m2)
        # Must not mutate input messages in-place
        self.assertEqual(m1[1]['content'], orig_m1_u)
        # System prefix must be 100% byte-identical across different timestamps, tool counters, and customers
        self.assertEqual(s1[0]['content'], s2[0]['content'])
        self.assertIn('Your goal: 첫째 문단 규칙입니다.\n\n둘째 문단 규칙입니다.', s1[0]['content'])
        self.assertIn('Your notes:\n고정 메모 1\n\n고정 메모 2', s1[0]['content'])
        self.assertIn('- check_item_inventory (v27): 재고 확인', s1[0]['content'])
        self.assertNotIn('used 100', s1[0]['content'])
        self.assertNotIn('Time now:', s1[0]['content'])
        # Dynamic parts must stay in user message
        self.assertIn('Time now: 2026-12-05 08:10:01', s1[1]['content'])
        self.assertIn('배추김치 있나요?', s1[1]['content'])
        self.assertIn('Live stock now (08:10:01', s1[1]['content'])
        self.assertIn('Time now: 2026-12-05 08:14:55', s2[1]['content'])
        self.assertIn('둥굴레차 얼마예요?', s2[1]['content'])

    def test_split_preserves_empty_event_wake_and_non_kit_messages(self):
        # Wake run with no waiting messages
        m_wake = [
            {'role': 'system', 'content': 'SYS'},
            {'role': 'user', 'content': (
                'You are nocha12.\n\n'
                'Market: https://market.ourolabs.ai. Time now: 2026-12-05 08:15:00 KST (1796426100).\n\n'
                'Your goal: 목표\n\nYour notes:\n메모\n\n'
                'Supply window status (known): CLOSED now; next opens at 08:25:00.'
            )},
        ]
        sw = rec.split_static_for_cache(m_wake)
        self.assertIn('Your goal: 목표', sw[0]['content'])
        self.assertIn('Your notes:\n메모', sw[0]['content'])
        self.assertIn('Time now: 2026-12-05 08:15:00', sw[1]['content'])
        self.assertIn('Supply window status (known): CLOSED now', sw[1]['content'])

        # Short custom test prompt without kit markers is untouched
        custom = [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'hello'}]
        sc = rec.split_static_for_cache(custom)
        self.assertEqual(sc, custom)

    def test_split_does_not_misfire_when_notes_contains_bracket_text(self):
        m = self._sample_messages('2026-12-05 08:10:01 KST (1796425801)', 10, '우유 주세요')
        m[1]['content'] = m[1]['content'].replace(
            '고정 메모 2',
            '고정 메모 2\n\n[참고] 일반 브래킷 메모는 동적 꼬리가 아님'
        )
        s = rec.split_static_for_cache(m)
        self.assertIn('[참고] 일반 브래킷 메모는 동적 꼬리가 아님', s[0]['content'])
        self.assertIn('우유 주세요', s[1]['content'])


class TestOpenRouterUsageAndProvider(unittest.TestCase):
    def test_openrouter_request_adds_provider_and_logs_usage_without_key(self):
        fake_resp = {
            'provider': 'OpenAI',
            'model': 'openai/gpt-6-luna',
            'choices': [{'message': {'content': '{"thought":"ok","action":"sleep","args":{"seconds":60}}'}}],
            'usage': {
                'prompt_tokens': 11290,
                'completion_tokens': 120,
                'cost': 0.00019,
                'prompt_tokens_details': {'cached_tokens': 11229, 'cache_write_tokens': 58},
                'completion_tokens_details': {'reasoning_tokens': 80},
            },
        }
        captured = {}

        class _Resp:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return json.dumps(fake_resp).encode()

        def fake_urlopen(req, timeout=60):
            captured['url'] = req.full_url
            captured['body'] = json.loads(req.data.decode())
            return _Resp()

        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            m_obj = types.SimpleNamespace(
                base='https://openrouter.ai/api/v1',
                model='openai/gpt-6-luna',
                key='sk-or-v1-SECRET-DO-NOT-LOG',
                ctx=None,
            )
            msgs = [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'U'}]
            with mock.patch('urllib.request.urlopen', side_effect=fake_urlopen):
                out = rec.openrouter_complete(m_obj, msgs, logs, max_tokens=400, timeout=30)
            self.assertIn('"sleep"', out)
            self.assertEqual(captured['body']['provider'], {'order': ['OpenAI'], 'allow_fallbacks': True})
            usage_file = logs / 'llm-usage.jsonl'
            self.assertTrue(usage_file.exists())
            raw = usage_file.read_text()
            self.assertNotIn('SECRET', raw)
            row = json.loads(raw.splitlines()[-1])
            self.assertEqual(row['provider'], 'OpenAI')
            self.assertEqual(row['pt'], 11290)
            self.assertEqual(row['cached'], 11229)
            self.assertEqual(row['cwrite'], 58)
            self.assertEqual(row['ct'], 120)
            self.assertEqual(row['rsn'], 80)
            self.assertAlmostEqual(row['cost'], 0.00019, places=6)


class TestAutoSleepAndStockDedup(unittest.TestCase):
    def _make_fake_ak(self, responses, tool_handler):
        ak = types.SimpleNamespace()
        ak.mk = types.SimpleNamespace()
        ak.A2A_WAIT = 80
        ak.parse = lambda raw: json.loads(raw)
        ak.log = lambda line='': None

        calls = []
        prompts = []

        class Model:
            base = 'http://test.local/v1'
            model = 'test-model'
            key = ''
            ctx = None

            def complete(self, messages, max_tokens=4000, timeout=180):
                prompts.append([dict(m) for m in messages])
                return responses.pop(0)

        class Toolbox:
            tools = {
                'check_item_inventory': {'perm': {}},
                'customer_memory': {'perm': {}},
                'customer_profile': {'perm': {}},
                'private_checkout': {'perm': {}},
                'restock_shoutout': {'perm': {}},
                'write_shop_card': {'perm': {}},
            }

            def call(self, name, args):
                calls.append((name, args))
                return tool_handler(name, args)

        class Mind:
            def __init__(self):
                self.inbox = queue.Queue()
                self.pending = {}
                self.wake_at = 0.0
                self.agent = {'max_steps': 20, 'run_minutes': 5}
                self.model = Model()
                self.toolbox = Toolbox()
                self.root = None

            def fresh(self):
                out = []
                while True:
                    try:
                        out.append(self.inbox.get_nowait())
                    except queue.Empty:
                        return [e for e in out if not e.done.is_set()]

            def reply(self, args):
                ev = self.pending.get(str(args.get('to')))
                if ev is None:
                    return 'error: missing'
                ev.answer = {'reply': args.get('text', ''), 'state': args.get('state') or 'input_required'}
                ev.done.set()
                self.pending.pop(ev.id, None)
                return 'sent'

            def run_once(self, events):
                messages = [{'role': 'system', 'content': 'SYS'},
                            {'role': 'user', 'content': 'Messages waiting for you:\n' + json.dumps([e.view() for e in events], ensure_ascii=False)}]
                for _ in range(10):
                    raw = self.model.complete(messages)
                    mv = ak.parse(raw)
                    messages.append({'role': 'assistant', 'content': raw})
                    act = mv['action']
                    args = mv.get('args') or {}
                    if act == 'sleep':
                        return
                    if act == 'reply':
                        out = self.reply(args)
                    else:
                        out = self.toolbox.call(act, args)
                    messages.append({'role': 'user', 'content': 'Observation: ' + json.dumps(out, ensure_ascii=False)})

            def loop(self):
                pass

            def deliver(self, ev):
                self.pending[ev.id] = ev
                self.inbox.put(ev)
                return ev

        ak.Model = Model
        ak.Toolbox = Toolbox
        ak.Mind = Mind
        return ak, calls, prompts

    def test_followup_auto_sleeps_without_extra_llm_call_when_mem_update_low(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm2', 'text': '배추김치 10,560크레딧 결제서 안내드려요.', 'state': 'completed'}}),
            # If auto-sleep fails, this second response would be consumed!
            json.dumps({'thought': 'should not be called', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]

        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            return {'ok': True, 'result': {'ok': True}}

        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich

        def fake_route_rich(evs, seen_ids, **kw):
            return {
                'hint': '[m2] order',
                'skus': ['G1'],
                'preloaded': [],
                'decisions': [{'id': 'm2', 'intent': 'order', 'conf': 0.95, 'none_prob': 0.0, 'checkout_now': 0.8, 'memory_update': 0.1}],
            }

        R.route_rich = fake_route_rich
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.root = Path(d)
                ev = _Ev('m2', '네 10,560원으로 주세요', history=[{'them': '배추김치 있나요?', 'you': '네 10,560크레딧입니다.'}])
                m.pending[ev.id] = ev
                # Run as worker (parallel A2A conversation)
                ak.Mind.deliver(m, ev)
                ev.done.wait(timeout=5)
                time.sleep(0.15)
                # Only 1 LLM call should have been made (reply -> auto-sleep without 2nd LLM call!)
                self.assertEqual(len(prompts), 1, f'Expected 1 LLM call (auto-sleep), got {len(prompts)}')
                self.assertEqual(len(responses), 1)
        finally:
            R.route_rich = saved_rich

    def test_followup_does_not_auto_sleep_when_jev_signals_memory_update(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm3', 'text': '네 다음에도 챙겨드릴게요.'}}),
            json.dumps({'thought': 'save pref', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수', 'fields': {'선호': '저염'}}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]

        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            return {'ok': True, 'result': {'ok': True}}

        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich

        def fake_route_rich(evs, seen_ids, **kw):
            return {
                'hint': '[m3] stock',
                'skus': ['G1'],
                'preloaded': [],
                'decisions': [{'id': 'm3', 'intent': 'stock', 'conf': 0.9, 'none_prob': 0.0, 'checkout_now': 0.0, 'memory_update': 0.85}],
            }

        R.route_rich = fake_route_rich
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.root = Path(d)
                ev = _Ev('m3', '앞으로 저염 김치만 찾을 거예요', history=[{'them': '김치 있나요?', 'you': '네 있어요.'}])
                ak.Mind.deliver(m, ev)
                ev.done.wait(timeout=5)
                time.sleep(0.15)
                # Must allow customer_memory(update) to run, then auto-sleep after update (2 LLM calls total, not 1 and not 3!)
                self.assertEqual(len(prompts), 2)
                self.assertTrue(any(n == 'customer_memory' and a.get('op') == 'update' for n, a in calls))
        finally:
            R.route_rich = saved_rich

    def test_unchanged_live_stock_dedup_within_same_run(self):
        inv = {'ok': True, 'units': 5, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [5, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 'step1', 'action': 'customer_profile', 'args': {'customer': 'x'}}),
            json.dumps({'thought': 'step2', 'action': 'reply', 'args': {'to': 'm4', 'text': '네 있습니다.'}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]

        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            return {'ok': True, 'result': {'ok': True}}

        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_every = rec.STOCK_EVERY
        rec.STOCK_EVERY = 0  # force re-check on step 2
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.root = Path(d)
                ev = _Ev('m4', '김치 있나요?')
                m.pending[ev.id] = ev
                ak.Mind.run_once(m, [ev])
                self.assertGreaterEqual(len(prompts), 2)
                # Step 1 gets full Live stock now JSON; Step 2 gets compact unchanged notice
                self.assertIn('Live stock now (', prompts[0][-1]['content'])
                self.assertIn('Live stock unchanged (', prompts[1][-1]['content'])
                self.assertNotIn('배추김치 2kg', prompts[1][-1]['content'])
        finally:
            rec.STOCK_EVERY = saved_every


    def test_changed_live_stock_reattaches_full_json(self):
        state = {'n': 0}
        inv1 = {'ok': True, 'units': 5, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [5, 10560, 9000, 30]}}]}
        inv2 = {'ok': True, 'units': 4, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [4, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 's1', 'action': 'customer_profile', 'args': {'customer': 'x'}}),
            json.dumps({'thought': 's2', 'action': 'reply', 'args': {'to': 'm5', 'text': '네 있습니다.'}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]

        def handler(name, args):
            if name == 'check_item_inventory':
                state['n'] += 1
                return {'ok': True, 'result': inv1 if state['n'] == 1 else inv2}
            return {'ok': True, 'result': {'ok': True}}

        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_every = rec.STOCK_EVERY
        rec.STOCK_EVERY = 0
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.root = Path(d)
                ev = _Ev('m5', '김치 있나요?')
                m.pending[ev.id] = ev
                ak.Mind.run_once(m, [ev])
                self.assertIn('"units": 5', prompts[0][-1]['content'])
                self.assertIn('Live stock now (', prompts[1][-1]['content'])
                self.assertIn('"units": 4', prompts[1][-1]['content'])
        finally:
            rec.STOCK_EVERY = saved_every

    def test_first_turn_new_customer_does_not_auto_sleep_before_memory_update(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'm6', 'text': '배추김치 10,560크레딧이에요.'}}),
            json.dumps({'thought': 'mem', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수', 'fields': {'선호': ['배추김치']}}}),
            json.dumps({'thought': 'should_not_run', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]

        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            return {'ok': True, 'result': {'ok': True}}

        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich

        def fake_route_rich(evs, seen_ids, **kw):
            return {
                'hint': '[m6] stock',
                'skus': ['G1'],
                'preloaded': [],
                'decisions': [{'id': 'm6', 'intent': 'stock', 'conf': 0.95, 'none_prob': 0.0, 'checkout_now': 0.0, 'memory_update': 0.05}],
            }

        R.route_rich = fake_route_rich
        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                rec.install(ak, logs)
                m = ak.Mind()
                m.root = Path(d)
                # Empty history -> first turn -> MUST NOT skip customer_memory(update)
                ev = _Ev('m6', '배추김치 있나요?', history=[])
                ak.Mind.deliver(m, ev)
                ev.done.wait(timeout=5)
                time.sleep(0.15)
                self.assertEqual(len(prompts), 2)
                self.assertTrue(any(n == 'customer_memory' and a.get('op') == 'update' for n, a in calls))
                self.assertEqual(len(responses), 1)
        finally:
            R.route_rich = saved_rich

    def test_prompt_cache_killswitch_keeps_original_messages(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
        responses = [json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 60}})]
        ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv})
        with tempfile.TemporaryDirectory() as d:
            ops_d = Path(d) / 'ops'
            ops_d.mkdir()
            (ops_d / 'prompt_cache.off').write_text('off')
            logs = Path(d) / 'logs'
            rec.install(ak, logs)
            m = ak.Mind()
            m.root = Path(d)
            msgs = [
                {'role': 'system', 'content': 'SYS'},
                {'role': 'user', 'content': 'You are nocha12.\n\nMarket: https://x. Time now: 2026-12-05 08:10:00 KST.\n\nYour goal: G\n\nYour notes:\nN'},
            ]
            ak.Model.complete(m.model, msgs)
            self.assertEqual(prompts[0][0]['content'], 'SYS')
            self.assertIn('Your goal: G', prompts[0][1]['content'])


    def test_c1_followup_fails_closed_when_memory_update_missing_or_nan(self):
        for bad_mu in (None, float('nan'), True):
            with self.subTest(bad_mu=bad_mu):
                inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
                responses = [
                    json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'mc1', 'text': '네 있어요.'}}),
                    json.dumps({'thought': 'mem', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수', 'fields': {'a': 1}}}),
                    json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
                ]
                ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv if n == 'check_item_inventory' else {'ok': True}})
                saved_rich = R.route_rich
                R.route_rich = lambda evs, seen_ids, **kw: {
                    'hint': '[mc1] order', 'skus': ['G1'], 'preloaded': [],
                    'decisions': [{'id': 'mc1', 'intent': 'order', 'conf': 0.95, 'none_prob': 0.0, 'checkout_now': 0.8, 'memory_update': bad_mu}],
                }
                try:
                    with tempfile.TemporaryDirectory() as d:
                        rec.install(ak, Path(d) / 'logs')
                        m = ak.Mind(); m.root = Path(d)
                        ev = _Ev('mc1', '주세요', history=[{'them': '김치?', 'you': '네 있어요.'}])
                        ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                        self.assertEqual(len(prompts), 2, f'must not auto-sleep on bad_mu={bad_mu}')
                finally:
                    R.route_rich = saved_rich

    def test_i4_haggle_and_busy_timeout_history_do_not_bypass_memory_update(self):
        for intent, hist in (
            ('haggle', [{'them': '얼마예요?', 'you': '10,560크레딧입니다.'}]),
            ('order', [{'them': '김치?', 'you': '잠시 바빠서 답을 못 했어요. 같은 대화로 다시 말씀해 주세요.'}]),
        ):
            with self.subTest(intent=intent):
                inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
                responses = [
                    json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'mi4', 'text': '네 안내드려요.'}}),
                    json.dumps({'thought': 'mem', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수', 'fields': {'a': 1}}}),
                    json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
                ]
                ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv if n == 'check_item_inventory' else {'ok': True}})
                saved_rich = R.route_rich
                R.route_rich = lambda evs, seen_ids, **kw: {
                    'hint': f'[mi4] {intent}', 'skus': ['G1'], 'preloaded': [],
                    'decisions': [{'id': 'mi4', 'intent': intent, 'conf': 0.95, 'none_prob': 0.0, 'checkout_now': 0.2, 'memory_update': 0.05}],
                }
                try:
                    with tempfile.TemporaryDirectory() as d:
                        rec.install(ak, Path(d) / 'logs')
                        m = ak.Mind(); m.root = Path(d)
                        ev = _Ev('mi4', '조금만 깎아주세요', history=hist)
                        ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                        self.assertEqual(len(prompts), 2)
                finally:
                    R.route_rich = saved_rich

    def test_i2_openrouter_http200_error_and_null_message_raise_retryable_errors_without_logging(self):
        for payload, exc_type in (
            ({'error': {'code': 502, 'message': 'upstream bad gateway'}}, OSError),
            ({'choices': [{'message': None}]}, ValueError),
        ):
            with self.subTest(payload=payload):
                class _Resp:
                    def __enter__(self): return self
                    def __exit__(self, *a): return False
                    def read(self): return json.dumps(payload).encode()
                with tempfile.TemporaryDirectory() as d:
                    logs = Path(d) / 'logs'; logs.mkdir()
                    m_obj = types.SimpleNamespace(base='https://openrouter.ai/api/v1', model='openai/gpt-6-luna', key='k', ctx=None)
                    with mock.patch('urllib.request.urlopen', return_value=_Resp()):
                        with self.assertRaises(exc_type):
                            rec.openrouter_complete(m_obj, [{'role': 'user', 'content': 'hi'}], logs, timeout=10)
                    self.assertFalse((logs / 'llm-usage.jsonl').exists())

    def test_i1_stock_dedup_reattaches_when_previous_snapshot_trimmed(self):
        inv = {'ok': True, 'units': 5, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [5, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 's1', 'action': 'customer_profile', 'args': {'customer': 'x'}}),
            json.dumps({'thought': 's2', 'action': 'reply', 'args': {'to': 'mi1', 'text': '네 있습니다.'}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv if n == 'check_item_inventory' else {'ok': True}})
        # Intercept second call's messages to simulate CONTEXT_CHARS trimming the first snapshot
        orig_complete = ak.Model.complete
        step = {'n': 0}
        def trimming_complete(self, messages, *a, **k):
            step['n'] += 1
            return orig_complete(self, messages, *a, **k)
        ak.Model.complete = trimming_complete
        # Simulate main loop trimming message[1] after step 1 via custom run_once
        orig_run = ak.Mind.run_once
        def run_with_trim(self, events):
            messages = [{'role': 'system', 'content': 'SYS'},
                        {'role': 'user', 'content': 'Messages waiting for you:\n' + json.dumps([e.view() for e in events], ensure_ascii=False)}]
            for idx in range(3):
                if idx == 1:
                    messages[1] = {'role': 'user', 'content': '(Earlier steps trimmed)'}
                raw = self.model.complete(messages)
                mv = ak.parse(raw)
                messages.append({'role': 'assistant', 'content': raw})
                if mv['action'] == 'sleep':
                    return
                out = self.reply(mv.get('args') or {}) if mv['action'] == 'reply' else self.toolbox.call(mv['action'], mv.get('args') or {})
                messages.append({'role': 'user', 'content': 'Observation: ' + json.dumps(out, ensure_ascii=False)})
        ak.Mind.run_once = run_with_trim
        saved_every = rec.STOCK_EVERY
        rec.STOCK_EVERY = 0
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('mi1', '김치 있나요?')
                m.pending[ev.id] = ev
                ak.Mind.run_once(m, [ev])
                self.assertIn('Live stock now (', prompts[0][-1]['content'])
                self.assertIn('Live stock now (', prompts[1][-1]['content'])
                self.assertIn('배추김치 2kg', prompts[1][-1]['content'])
        finally:
            rec.STOCK_EVERY = saved_every

    def test_r2_i1_aliased_history_mutated_by_uvicorn_after_reply_does_not_bypass_memory_update(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '배추김치 2kg', 'grades': {'C': [3, 10560, 9000, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'mr2', 'text': '네 배추김치 10,560크레딧이에요.'}}),
            json.dumps({'thought': 'mem', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수', 'fields': {'a': 1}}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv if n == 'check_item_inventory' else {'ok': True}})
        # Simulate agent_kit.py:428,689-690: ev.history IS shared hist, mutated immediately when ev.done.set() fires
        shared_hist = [{'them': '김치 있나요?'}, {'you': '잠시 바빠서 답을 못 했어요. 같은 대화로 다시 말씀해 주세요.'}]
        orig_reply = ak.Mind.reply
        def reply_and_mutate_hist(self, args):
            res = orig_reply(self, args)
            if res == 'sent':
                shared_hist.append({'them': '김치 있나요?'})
                shared_hist.append({'you': args.get('text', '')})
            return res
        ak.Mind.reply = reply_and_mutate_hist
        saved_rich = R.route_rich
        R.route_rich = lambda evs, seen_ids, **kw: {
            'hint': '[mr2] order', 'skus': ['G1'], 'preloaded': [],
            'decisions': [{'id': 'mr2', 'intent': 'order', 'conf': 0.95, 'none_prob': 0.0, 'checkout_now': 0.8, 'memory_update': 0.05}],
        }
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('mr2', '김치 있나요?')
                ev.history = shared_hist  # aliased, NOT copied
                ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                self.assertEqual(len(prompts), 2, 'must not treat aliased post-reply hist mutation as real followup')
                self.assertTrue(any(n == 'customer_memory' and a.get('op') == 'update' for n, a in calls))
        finally:
            R.route_rich = saved_rich

    def test_auditfix_known_returning_customer_first_turn_auto_sleeps_when_mem_low(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '둥굴레차 60g', 'grades': {'B': [3, 4120, 3400, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'mk1', 'text': '둥굴레차 60g B등급 4,120크레딧 있습니다.'}}),
            json.dumps({'thought': 'should_not_run', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            if name == 'customer_memory' and args.get('op') == 'get':
                return {'ok': True, 'result': {'new': False, '방문 횟수': 5, '고정 정보': {'사는 동네': '산밑'}}}
            return {'ok': True, 'result': {'ok': True}}
        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich
        R.route_rich = lambda evs, seen_ids, **kw: {
            'hint': '[mk1] stock', 'skus': ['G1'], 'preloaded': [],
            'decisions': [{'id': 'mk1', 'intent': 'stock', 'conf': 0.98, 'none_prob': 0.01, 'checkout_now': 0.02, 'memory_update': 0.30}],
        }
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('mk1', '둥굴레차 60g 있나요?')
                ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                self.assertEqual(len(prompts), 1, f'Known returning customer with low mem_update should auto-sleep in 1 call, got {len(prompts)}')
        finally:
            R.route_rich = saved_rich

    def test_auditfix_refusal_auto_sleeps_only_after_declined_logged(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '취나물', 'grades': {'C': [3, 2450, 1800, 30]}}]}
        responses = [
            json.dumps({'thought': 'log declined', 'action': 'restock_shoutout', 'args': {'op': 'declined', 'customer': '김철수-1234', 'sku': 'G1'}}),
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'mrf1', 'text': '알겠습니다. 편하실 때 들러 주세요.'}}),
            json.dumps({'thought': 'should_not_run', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            if name == 'customer_memory' and args.get('op') == 'get':
                return {'ok': True, 'result': {'new': False, '방문 횟수': 3, '고정 정보': {'사는 동네': '장터'}}}
            return {'ok': True, 'result': {'ok': True}}
        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich
        R.route_rich = lambda evs, seen_ids, **kw: {
            'hint': '[mrf1] refusal', 'skus': ['G1'], 'preloaded': [],
            'decisions': [{'id': 'mrf1', 'intent': 'refusal', 'conf': 0.85, 'none_prob': 0.2, 'checkout_now': 0.0, 'memory_update': 0.35}],
        }
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('mrf1', '대체품은 괜찮습니다. 안 살게요.', history=[{'them': '양파 있나요?', 'you': '취나물은 있어요.'}])
                ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                self.assertEqual(len(prompts), 2, f'refusal after declined+reply should auto-sleep without 3rd call, got {len(prompts)}')
        finally:
            R.route_rich = saved_rich

    def test_auditfix_dispute_message_never_auto_sleeps(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '돼지갈비1kg', 'grades': {'B': [3, 9300, 8000, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'md1', 'text': '확인해 보겠습니다.'}}),
            json.dumps({'thought': 'mem', 'action': 'customer_memory', 'args': {'op': 'update', 'customer': '김철수-1234', 'fields': {'불만·환불': '오배송 환불 요청'}}}),
            json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        def handler(name, args):
            if name == 'check_item_inventory':
                return {'ok': True, 'result': inv}
            if name == 'customer_memory' and args.get('op') == 'get':
                return {'ok': True, 'result': {'new': False, '방문 횟수': 5, '고정 정보': {'사는 동네': '산밑'}}}
            return {'ok': True, 'result': {'ok': True}}
        ak, calls, prompts = self._make_fake_ak(responses, handler)
        saved_rich = R.route_rich
        R.route_rich = lambda evs, seen_ids, **kw: {
            'hint': '[md1] order', 'skus': ['G1'], 'preloaded': [],
            'decisions': [{'id': 'md1', 'intent': 'order', 'conf': 0.9, 'none_prob': 0.01, 'checkout_now': 0.0, 'memory_update': 0.2}],
        }
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('md1', '다른 상품명이 찍혔습니다. 결제 취소·환불 처리 부탁드립니다.')
                ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                self.assertGreaterEqual(len(prompts), 2, 'Dispute message must NEVER auto-sleep')
                self.assertTrue(any(n == 'customer_memory' and a.get('op') == 'update' for n, a in calls))
        finally:
            R.route_rich = saved_rich

    def test_auditfix_anon_app_guest_auto_sleeps_after_reply(self):
        inv = {'ok': True, 'units': 3, 'skus': [{'sku': 'G1', 'name': '둥굴레차 60g', 'grades': {'B': [3, 4120, 3400, 30]}}]}
        responses = [
            json.dumps({'thought': 'reply', 'action': 'reply', 'args': {'to': 'ma1', 'text': '둥굴레차 60g B등급 4,120크레딧입니다.'}}),
            json.dumps({'thought': 'should_not_run', 'action': 'sleep', 'args': {'seconds': 300}}),
        ]
        ak, calls, prompts = self._make_fake_ak(responses, lambda n, a: {'ok': True, 'result': inv if n == 'check_item_inventory' else {'ok': True}})
        saved_rich = R.route_rich
        R.route_rich = lambda evs, seen_ids, **kw: {
            'hint': '[ma1] stock', 'skus': ['G1'], 'preloaded': [],
            'decisions': [{'id': 'ma1', 'intent': 'stock', 'conf': 0.95, 'none_prob': 0.01, 'checkout_now': 0.0, 'memory_update': 0.8}],
        }
        try:
            with tempfile.TemporaryDirectory() as d:
                rec.install(ak, Path(d) / 'logs')
                m = ak.Mind(); m.root = Path(d)
                ev = _Ev('ma1', '둥굴레차 있나요?', frm='a person in your app')
                ak.Mind.deliver(m, ev); ev.done.wait(timeout=5); time.sleep(0.12)
                self.assertEqual(len(prompts), 1, f'App guest should auto-sleep in 1 call, got {len(prompts)}')
        finally:
            R.route_rich = saved_rich


if __name__ == '__main__':
    unittest.main()
