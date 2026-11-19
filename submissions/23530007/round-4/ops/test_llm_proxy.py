#!/usr/bin/env python3
"""Tests for ops/llm_proxy.py. The default run uses a fake Anthropic client: no network, no key, no cost.

    .venv/bin/python ops/test_llm_proxy.py                       # unit and HTTP tests (HTTP on port 18790)
    R4_PROXY_LIVE=1 .venv/bin/python ops/test_llm_proxy.py LiveSmokeTest -v
                                                                 # real API through the kit's own client, capped
Test files (configs, ledgers, token stores) go to $R4_PROXY_TEST_DIR, or a new temporary folder; never to logs/.
"""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import llm_proxy as lp  # noqa: E402

KIT_DIR = Path(os.environ.get("R4_KIT_DIR") or HERE.parents[3] / "scripts" / "round4")
PORT = int(os.environ.get("R4_PROXY_TEST_PORT", "18790"))
SCRATCH = Path(os.environ.get("R4_PROXY_TEST_DIR") or tempfile.mkdtemp(prefix="llm-proxy-test-"))
SCRATCH.mkdir(parents=True, exist_ok=True)
SEOUL = ZoneInfo("Asia/Seoul")
T0 = datetime(2026, 11, 19, 12, 0, 0, tzinfo=SEOUL).timestamp()
MOVE = '{"thought": "nothing waits; rest", "action": "sleep", "args": {"seconds": 300, "why": "quiet"}}'


def kit_module():
    """The kit's agent_kit module (read-only), or None when it cannot be imported here."""
    if str(KIT_DIR) not in sys.path:
        sys.path.insert(0, str(KIT_DIR))
    try:
        import agent_kit
        return agent_kit
    except Exception:                               # missing kit dependencies: the kit tests skip
        return None


def message(text=MOVE, model="claude-sonnet-5-5", stop="end_turn", usage=None, content=None, **extra):
    from anthropic.types.beta import BetaMessage
    u = {"input_tokens": 100, "output_tokens": 50, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    u.update(usage or {})
    if content is None:
        content = [{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": text}]
    return BetaMessage.model_validate({"id": "msg_test", "type": "message", "role": "assistant", "model": model,
                                       "content": content, "stop_reason": stop, "stop_sequence": None, "usage": u,
                                       **extra})


def api_error(cls, status, headers=None, type_="api_error", text="boom", code=None):
    import httpx2
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    body = {"type": "error", "error": {"type": type_, "message": text}}
    if code:
        body["error"]["details"] = {"error_code": code}
    return cls(text, response=httpx2.Response(status, headers=headers or {}, request=req), body=body)


class FakeAnthropic:
    """Stands in for anthropic.Anthropic: records every create() call and answers from a script of messages,
    exceptions, or functions of the call's kwargs."""

    def __init__(self):
        self.calls, self.script = [], []
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        step = self.script.pop(0) if self.script else message()
        if callable(step) and not isinstance(step, BaseException):
            step = step(kw)
        if isinstance(step, BaseException):
            raise step
        return step


def deep_update(d, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            deep_update(d[k], v)
        else:
            d[k] = v
    return d


class Harness:
    """A proxy on a temporary config with a fake client and a clock the test moves."""

    def __init__(self, **over):
        self.dir = Path(tempfile.mkdtemp(prefix="t-", dir=SCRATCH))
        self.config_path = self.dir / "llm.json"
        self.config = deep_update({
            "listen": f"127.0.0.1:{PORT}", "day_tz": "Asia/Seoul",
            "ledger": str(self.dir / "llm_usage.jsonl"), "tokens_file": str(self.dir / "tokens.key"),
            "timeout_s": 30, "retries": 1, "retry_max_wait_s": 2, "retry_backoff_s": 0.01,
            "keepalive": {"after_s": 5, "every_s": 5},
            "clients": {"agent": {"model": "claude-sonnet-5-5", "effort": "medium", "max_tokens": 12000, "cache": True},
                        "cust": {"model": "claude-haiku-5-5", "effort": "low", "max_tokens": 4000, "cache": True},
                        "free": {"model": None, "cache": False}},
            "budget": {"total_usd": 10, "daily_usd": 3, "hourly_usd": 1, "downgrade_model": "claude-haiku-5-5",
                       "on_total_exhausted": "refuse"},
            "fallbacks": {"claude-opus-5-5": "default", "claude-sonnet-5-5": "default"},
        }, over)
        self.stamp = time.time_ns() - 10**10
        self.write()
        self.fake, self.now, self.slept, self.logs = FakeAnthropic(), [T0], [], []
        self.proxy = lp.Proxy(self.config_path, client_factory=lambda: self.fake, clock=lambda: self.now[0],
                              sleep=self.slept.append)
        self.server = self.thread = None

    def write(self, text=None):
        self.config_path.write_text(text if text is not None else json.dumps(self.config), encoding="utf-8")
        self.stamp += 10**9                         # a new mtime on every write, however fast the writes come
        os.utime(self.config_path, ns=(self.stamp, self.stamp))

    def token(self, client):
        return lp.ensure_token(self.config["tokens_file"], client)

    def ledger(self):
        p = Path(self.config["ledger"])
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def add_spend(self, client, usd, at, model="claude-sonnet-5-5"):
        self.proxy.ledger.append({"ts": at, "client": client, "model": model, "cost_usd": usd, "status": "ok"})

    def serve(self):
        self.server = lp.make_server(self.proxy, "127.0.0.1", PORT)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{PORT}"

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


def post(body, token=None, path="/v1/chat/completions", timeout=30, raw=None):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    conn.request("POST", path, body=raw if raw is not None else json.dumps(body).encode(), headers=headers)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, r.headers, data


def get(path):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    conn.request("GET", path)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, json.loads(data)


def chat(*turns, model="claude-sonnet-5-5", **extra):
    msgs = [{"role": r, "content": c} for r, c in turns]
    return dict({"model": model, "messages": msgs, "max_tokens": 4000}, **extra)


class Quiet(unittest.TestCase):
    def setUp(self):
        self.saved_log, self.logs = lp.log, []
        lp.log = self.logs.append
        self.h = None

    def tearDown(self):
        if self.h:
            self.h.close()
        lp.log = self.saved_log

    def harness(self, **over):
        self.h = Harness(**over)
        return self.h


# --- conversion

class ConvertTest(unittest.TestCase):
    def test_system_developer_and_merging(self):
        system, msgs = lp.convert([
            {"role": "system", "content": "WORLD"}, {"role": "developer", "content": [{"type": "text", "text": "DEV"}]},
            {"role": "user", "content": "context"}, {"role": "user", "content": "(Earlier steps were dropped)"},
            {"role": "assistant", "content": "a1"}, {"role": "assistant", "content": [{"type": "text", "text": "a2"}]},
            {"role": "user", "content": "obs"}])
        self.assertEqual(system[0]["text"], "WORLD\n\nDEV")
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual([b["text"] for b in msgs[0]["content"]], ["context", "(Earlier steps were dropped)"])
        self.assertEqual([b["text"] for b in msgs[1]["content"]], ["a1", "a2"])

    def test_cache_breakpoints_follow_the_kit_shape(self):
        # the kit after trimming: [system, context, "(Earlier steps...)", assistant, observation]
        system, msgs = lp.convert([{"role": "system", "content": "S"}, {"role": "user", "content": "CTX"},
                                   {"role": "user", "content": "(Earlier steps of this run were dropped)"},
                                   {"role": "assistant", "content": "A"}, {"role": "user", "content": "O"}])
        self.assertEqual(system[-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(msgs[0]["content"][0]["cache_control"], {"type": "ephemeral"})   # the run's context
        self.assertNotIn("cache_control", msgs[0]["content"][1])
        marks = sum("cache_control" in b for m in msgs for b in m["content"]) + 1
        self.assertLessEqual(marks + 1, 4)          # + the top-level automatic breakpoint: at most 4 in all

    def test_cache_off_and_1h(self):
        system, msgs = lp.convert([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}], cache=False)
        self.assertNotIn("cache_control", system[0])
        self.assertNotIn("cache_control", msgs[0]["content"][0])
        system, msgs = lp.convert([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}], ttl="1h")
        self.assertEqual(system[0]["cache_control"], {"type": "ephemeral", "ttl": "1h"})

    def test_first_turn_user_and_empty_text(self):
        system, msgs = lp.convert([{"role": "assistant", "content": "hi"}, {"role": "user", "content": "  "},
                                   {"role": "assistant", "content": ""}, {"role": "user", "content": None}])
        self.assertIsNone(system)
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user", "assistant", "user"])
        self.assertEqual(msgs[0]["content"][0]["text"], lp.START)
        self.assertEqual(msgs[2]["content"][0]["text"], lp.EMPTY["user"])
        self.assertEqual(msgs[3]["content"][0]["text"], lp.EMPTY["assistant"])
        self.assertIn("cache_control", msgs[2]["content"][0])          # the first user message as sent

    def test_rejections(self):
        for bad in ([], None, [{"role": "tool", "content": "x"}], [{"role": "user", "content": 5}],
                    [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}}]}],
                    [{"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]}],
                    [{"role": "system", "content": "only a system prompt"}]):
            with self.assertRaises(lp.ProxyError) as e:
                lp.convert(bad)
            self.assertEqual(e.exception.status, 400)

    def test_helpers(self):
        self.assertTrue(lp.supports_effort("claude-haiku-5-5"))
        self.assertTrue(lp.supports_effort("claude-sonnet-5-5"))
        self.assertFalse(lp.supports_effort("claude-haiku-4-5"))
        self.assertEqual(lp.thinking_for({"type": "disabled"}, "claude-haiku-5-5", "low"), {"type": "disabled"})
        self.assertIsNone(lp.thinking_for({"type": "disabled"}, "claude-sonnet-5-5", "low"))
        self.assertIsNone(lp.thinking_for({"type": "disabled"}, "claude-haiku-5-5", "max"))
        self.assertEqual(lp.thinking_for({"type": "between_tools"}, "claude-sonnet-5-5", "high"),
                         {"type": "between_tools"})
        self.assertIsNone(lp.thinking_for({"type": "between_tools"}, "claude-haiku-5-5", "low"))
        self.assertEqual(lp.stop_sequences("END"), ["END"])
        self.assertEqual(lp.stop_sequences(["a", " ", 3]), ["a"])


class RepairTest(unittest.TestCase):
    def kit_parse(self, text):
        kit = kit_module()
        return kit.parse(text) if kit else lp.first_move(text)

    def test_markup_around_a_json_move(self):
        # shapes seen live (2026-11-19): Haiku 5.5 at medium and Sonnet 5.5 at medium, thinking on
        for text in ('<parameter name="action">inventory</parameter>\n<parameter name="args">{}</parameter>\n'
                     '</invoke>\nby:\n\n{"thought": "pull the inventory", "action": "inventory", "args": {}}',
                     '<invoke name="reply">\n<parameter name="to">m1</parameter>\n<parameter name="text">안녕하세요'
                     '</parameter>\n</invoke>\n{"thought": "t", "action": "reply", "args": {"to": "m1", "text": "안녕"}}'):
            out, how = lp.repair(text)
            self.assertEqual(how, "markup")
            self.assertEqual(json.loads(out), self.kit_parse(text))    # the move the kit would have run, alone

    def test_a_call_written_only_as_markup(self):
        out, how = lp.repair('먼저 답합니다.\n<invoke name="reply">\n<parameter name="to">m1</parameter>\n'
                             '<parameter name="text">라면 4,800원입니다.\n유통기한 2027-05.</parameter>\n'
                             '<parameter name="state">input_required</parameter>\n</invoke>')
        self.assertEqual(how, "xml_call")
        self.assertEqual(json.loads(out), {"thought": "먼저 답합니다.", "action": "reply",
                                           "args": {"to": "m1", "text": "라면 4,800원입니다.\n유통기한 2027-05.",
                                                    "state": "input_required"}})
        self.assertEqual(self.kit_parse(out)["action"], "reply")
        out, how = lp.repair('<invoke name="sleep"><parameter name="seconds">300</parameter>'
                             '<parameter name="why">quiet</parameter></invoke>')
        self.assertEqual(json.loads(out)["args"], {"seconds": 300, "why": "quiet"})
        out, how = lp.repair('<parameter name="thought">check milk</parameter><parameter name="action">inventory'
                             '</parameter><parameter name="args">{"sku": "F-MILK-1L"}</parameter>')
        self.assertEqual(json.loads(out), {"thought": "check milk", "action": "inventory",
                                           "args": {"sku": "F-MILK-1L"}})

    def test_almost_json(self):
        # Haiku 5.5 at low effort, live: the outer object's closing brace is missing (end_turn, not max_tokens)
        b = ('{"thought": "Owner wants a summary.", "action": "reply", "args": {"to": "m45d2d3", "text": "현재 잔고 '
             '1,184,200 크레딧입니다. Nocha12 제안은 받지 않겠습니다."}')
        newline = '{"thought": "t", "action": "reply", "args": {"to": "m1", "text": "라면 4,800원\n우유 2,900원"}}'
        unclosed = '{"thought": "t", "action": "sleep", "args": {"seconds": 60, "why": "quiet'
        for text in (b, newline, unclosed):
            self.assertIsNone(self.kit_parse(text))
            out, how = lp.repair(text)
            self.assertEqual(how, "json")
            self.assertEqual(json.loads(out), json.JSONDecoder(strict=False).raw_decode(
                text + next(e for e in lp.LOOSE_ENDS if self._decodes(text + e)))[0])
            self.assertIsNotNone(self.kit_parse(out))
        self.assertEqual(json.loads(lp.repair(newline)[0])["args"]["text"], "라면 4,800원\n우유 2,900원")

    @staticmethod
    def _decodes(text):
        try:
            json.JSONDecoder(strict=False).raw_decode(text)
            return True
        except ValueError:
            return False

    def test_left_alone(self):
        for text in ('Sure: {"thought": "t", "action": "sleep", "args": {}}', "no move at all",
                     "<thinking>hmm</thinking> still no move", '<invoke name="rm -rf /"></invoke>',
                     '{"thought": "no action key", "args": {}', '{"a": 1} {"b": 2}'):
            self.assertEqual(lp.repair(text), (text, None))

    def test_a_call_cut_at_the_stop_sequence(self):
        # with "</invoke>" as a stop sequence the answer ends right before it
        out, how = lp.repair('<invoke name="inventory">\n<parameter name="sku">F-MILK-1L</parameter>\n')
        self.assertEqual((how, json.loads(out)["action"], json.loads(out)["args"]), ("xml_call", "inventory",
                                                                                      {"sku": "F-MILK-1L"}))

    def test_system_replace_and_client_stops(self):
        system, _ = lp.convert([{"role": "system", "content": 'say {"thought": "<your reasoning>"}'},
                                {"role": "user", "content": "u"}],
                               replace=[['"<your reasoning>"', '"<why, in one sentence>"']])
        self.assertEqual(system[0]["text"], 'say {"thought": "<why, in one sentence>"}')
        saved, lp.log = lp.log, (lambda m: None)
        try:
            h = Harness(clients={"agent": {"stop": ["</invoke>", "<function_results>"],
                                           "system_replace": [["WORLD", "EARTH"]]}})
            plan = h.proxy.prepare("agent", chat(("system", "WORLD"), ("user", "u"), stop="END"))
            self.assertEqual(plan.kwargs["stop_sequences"], ["</invoke>", "<function_results>", "END"])
            self.assertEqual(plan.kwargs["system"][0]["text"], "EARTH")
            h.config["clients"]["agent"]["stop"] = ["  "]
            h.write()                               # blank stops are refused; the last good settings stay
            self.assertEqual(h.proxy.prepare("agent", chat(("user", "u"))).kwargs["stop_sequences"],
                             ["</invoke>", "<function_results>"])
        finally:
            lp.log = saved

    def test_suffix_block_and_repair_in_a_call(self):
        system, _ = lp.convert([{"role": "system", "content": "WORLD"}, {"role": "user", "content": "u"}],
                               suffix="SUFFIX")
        self.assertEqual([b["text"] for b in system], ["WORLD", "SUFFIX"])
        self.assertNotIn("cache_control", system[0])
        self.assertEqual(system[1]["cache_control"], {"type": "ephemeral"})
        system, _ = lp.convert([{"role": "user", "content": "u"}], suffix="SUFFIX")
        self.assertEqual([b["text"] for b in system], ["SUFFIX"])
        saved, lp.log = lp.log, (lambda m: None)
        try:
            h = Harness(clients={"agent": {"system_suffix": "SUFFIX", "repair": True}})
            h.fake.script = [message(text='<invoke name="sleep"><parameter name="seconds">60</parameter></invoke>')]
            plan = h.proxy.prepare("agent", chat(("system", "WORLD"), ("user", "u")))
            status, out, _ = h.proxy.execute(plan)
            self.assertEqual([b["text"] for b in h.fake.calls[0]["system"]], ["WORLD", "SUFFIX"])
            self.assertEqual(json.loads(out["choices"][0]["message"]["content"])["action"], "sleep")
            self.assertEqual((out["x_proxy"]["repaired"], h.ledger()[-1]["repaired"]), ("xml_call", "xml_call"))
            h.fake.script = [message(text='<invoke name="sleep"></invoke>')]
            plan = h.proxy.prepare("cust", chat(("user", "u")))           # repair off: the text as written
            self.assertEqual(h.proxy.execute(plan)[1]["choices"][0]["message"]["content"],
                             '<invoke name="sleep"></invoke>')
        finally:
            lp.log = saved


# --- prices

class CostTest(unittest.TestCase):
    P = lp.DEFAULT_PRICES

    def t(self, i=0, cw=0, cr=0, out=0, w1h=0):
        return {"input_tokens": i, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr,
                "output_tokens": out, "cache_write_1h": w1h}

    def test_rates(self):
        self.assertAlmostEqual(lp.cost_of(self.P, "claude-sonnet-5-5", self.t(1000, 2000, 3000, 500)), 0.0123)
        self.assertAlmostEqual(lp.cost_of(self.P, "claude-opus-5-5", self.t(1000, 1000, 10000, 100)),
                               (4000 + 5000 + 2000 + 2000) / 1e6)
        self.assertAlmostEqual(lp.cost_of(self.P, "claude-haiku-5-5", self.t(1000, 0, 50000, 1000)), 0.0011)
        # over 100,000 prompt tokens (cache reads included) the whole Haiku request moves to the long rate card
        self.assertAlmostEqual(lp.cost_of(self.P, "claude-haiku-5-5", self.t(1000, 0, 100000, 1000)), 0.008)
        self.assertAlmostEqual(lp.cost_of(self.P, "claude-sonnet-5-5", self.t(0, 1000, 0, 0, w1h=400)), 0.0031)

    def test_dated_and_unknown_models(self):
        self.assertEqual(lp.price_for(self.P, "claude-sonnet-5-5-20261201")["input"], 2.0)
        unknown = lp.price_for(self.P, "claude-something-new")
        self.assertTrue(unknown["unknown"])
        self.assertEqual(unknown["output"], 25.0)   # the dearest known rate: the budget errs safe


# --- one call, start to end

class CallTest(Quiet):
    def run_call(self, client="agent", body=None):
        h = self.h
        plan = h.proxy.prepare(client, body or chat(("system", "WORLD"), ("user", "context")))
        return plan, h.proxy.execute(plan)

    def test_request_shape(self):
        h = self.harness()
        plan, (status, out, _) = self.run_call(body=chat(("system", "WORLD"), ("user", "ctx"), temperature=0.2,
                                                         top_p=0.9, stop=["END"]))
        kw = h.fake.calls[0]
        self.assertEqual(status, 200)
        self.assertEqual(kw["model"], "claude-sonnet-5-5")
        self.assertEqual(kw["max_tokens"], 12000)                      # the client's, not the kit's 4000
        self.assertEqual(kw["output_config"], {"effort": "medium"})
        self.assertEqual(kw["cache_control"], {"type": "ephemeral"})
        self.assertEqual(kw["betas"], [lp.FALLBACK_BETA])
        self.assertEqual(kw["fallbacks"], "default")
        self.assertEqual(kw["stop_sequences"], ["END"])
        self.assertEqual(kw["system"][0]["text"], "WORLD")
        for dropped in ("temperature", "top_p", "thinking"):
            self.assertNotIn(dropped, kw)
        self.assertGreater(kw["timeout"], 25)

    def test_haiku_has_no_fallback(self):
        h = self.harness()
        self.run_call("cust")
        kw = h.fake.calls[0]
        self.assertEqual((kw["model"], kw["max_tokens"], kw["output_config"]), ("claude-haiku-5-5", 4000,
                                                                                {"effort": "low"}))
        self.assertNotIn("fallbacks", kw)
        self.assertNotIn("betas", kw)

    def test_model_pass_through(self):
        h = self.harness()
        self.run_call("free", chat(("user", "u"), model="claude-haiku-5-5", max_tokens=777))
        kw = h.fake.calls[0]
        self.assertEqual((kw["model"], kw["max_tokens"]), ("claude-haiku-5-5", 777))
        self.assertNotIn("cache_control", kw)
        self.assertNotIn("output_config", kw)
        with self.assertRaises(lp.ProxyError) as e:
            h.proxy.prepare("free", chat(("user", "u"), model="gpt-4o"))
        self.assertEqual((e.exception.status, e.exception.code), (400, "model_not_allowed"))

    def test_refused_requests(self):
        h = self.harness()
        for client, body, status in (("nobody", chat(("user", "u")), 403),
                                     ("agent", chat(("user", "u"), stream=True), 400),
                                     ("agent", chat(("user", "u"), tools=[{"type": "function"}]), 400),
                                     ("agent", chat(("user", "u"), n=2), 400),
                                     ("agent", [1, 2], 400)):
            with self.assertRaises(lp.ProxyError) as e:
                h.proxy.prepare(client, body)
            self.assertEqual(e.exception.status, status)
        self.assertEqual(h.fake.calls, [])

    def test_response_mapping_and_ledger(self):
        h = self.harness()
        h.fake.script = [message(content=[{"type": "thinking", "thinking": "", "signature": "s"},
                                          {"type": "text", "text": "A"}, {"type": "text", "text": "B"}],
                                 usage={"input_tokens": 1000, "cache_creation_input_tokens": 2000,
                                        "cache_read_input_tokens": 3000, "output_tokens": 500,
                                        "output_tokens_details": {"thinking_tokens": 300}})]
        secret = "PROMPT-MARKER-7731"
        _, (status, out, headers) = self.run_call(body=chat(("system", "W " + secret), ("user", "ctx " + secret)))
        self.assertEqual(status, 200)
        self.assertEqual(out["object"], "chat.completion")
        self.assertEqual(out["choices"][0]["message"], {"role": "assistant", "content": "AB"})
        self.assertEqual(out["choices"][0]["finish_reason"], "stop")
        self.assertEqual(out["usage"]["prompt_tokens"], 6000)
        self.assertEqual(out["usage"]["completion_tokens"], 500)
        self.assertEqual(out["usage"]["total_tokens"], 6500)
        self.assertEqual(out["usage"]["prompt_tokens_details"]["cached_tokens"], 3000)
        self.assertAlmostEqual(out["usage"]["cost_usd"], 0.0123)
        row = h.ledger()[-1]
        for k in ("ts", "client", "model", "effort", "input_tokens", "cache_creation_input_tokens",
                  "cache_read_input_tokens", "output_tokens", "cost_usd", "latency_s", "status"):
            self.assertIn(k, row)
        self.assertEqual((row["client"], row["model"], row["effort"], row["status"], row["thinking_tokens"]),
                         ("agent", "claude-sonnet-5-5", "medium", "ok", 300))
        self.assertAlmostEqual(row["cost_usd"], 0.0123)
        text = Path(h.config["ledger"]).read_text(encoding="utf-8")
        self.assertNotIn(secret, text)              # never prompt text
        self.assertNotIn("r4p-", text)              # never tokens

    def test_finish_reasons(self):
        h = self.harness()
        for stop, finish in (("max_tokens", "length"), ("stop_sequence", "stop"), ("refusal", "content_filter"),
                             ("end_turn", "stop")):
            extra = {"stop_details": {"type": "refusal", "category": "cyber", "explanation": None}} \
                if stop == "refusal" else {}
            h.fake.script = [message(stop=stop, content=[] if stop == "refusal" else None, **extra)]
            _, (status, out, _) = self.run_call()
            self.assertEqual(out["choices"][0]["finish_reason"], finish)
            if stop == "refusal":
                self.assertEqual(out["choices"][0]["message"]["content"], "")
                self.assertEqual(out["choices"][0]["message"]["refusal"], "cyber")
                self.assertEqual((h.ledger()[-1]["status"], h.ledger()[-1]["refusal_category"]), ("refusal", "cyber"))

    def test_fallback_iterations_are_all_billed(self):
        h = self.harness()
        h.fake.script = [message(model="claude-sonnet-5", usage={
            "input_tokens": 1000, "cache_read_input_tokens": 2000, "output_tokens": 100,
            "iterations": [{"type": "message", "model": "claude-sonnet-5-5", "input_tokens": 500, "output_tokens": 0,
                            "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
                           {"type": "fallback_message", "model": "claude-sonnet-5", "input_tokens": 1000,
                            "output_tokens": 100, "cache_creation_input_tokens": 0,
                            "cache_read_input_tokens": 2000}]})]
        _, (status, out, _) = self.run_call()
        row = h.ledger()[-1]
        self.assertTrue(row["fallback"])
        self.assertEqual((row["model"], row["planned_model"]), ("claude-sonnet-5", "claude-sonnet-5-5"))
        self.assertAlmostEqual(row["cost_usd"], 0.001 + 0.0034)
        self.assertEqual(row["input_tokens"], 1500)

    def test_upstream_errors(self):
        import anthropic
        h = self.harness()
        cases = [
            (api_error(anthropic.BadRequestError, 400, type_="invalid_request_error", text="bad"), 400, None),
            (api_error(anthropic.AuthenticationError, 401, type_="authentication_error"), 502, None),
            (api_error(anthropic.NotFoundError, 404, type_="not_found_error"), 404, None),
            (api_error(anthropic.RateLimitError, 429, {"retry-after": "7"}, "rate_limit_error"), 429, "7"),
            (api_error(anthropic.RateLimitError, 429, {}, "rate_limit_error", code="enforced_spend_limit_reached"),
             429, None),
            (anthropic.APITimeoutError(request=None), 504, None),
        ]
        for err, status, retry_after in cases:
            h.fake.script = [err, err]
            _, (got, out, headers) = self.run_call()
            self.assertEqual(got, status, err)
            self.assertIn("error", out)
            self.assertEqual(headers.get("Retry-After"), retry_after)
            self.assertEqual(h.ledger()[-1]["status"], "error")
            self.assertEqual(h.ledger()[-1]["cost_usd"], 0)
        # retry-after 7 is over retry_max_wait_s (2), the spend cap never passes, a 400 is final: no retries
        self.assertEqual(len(h.fake.calls), len(cases))

    def test_one_retry_on_server_errors(self):
        import anthropic
        h = self.harness()
        h.fake.script = [api_error(anthropic.InternalServerError, 500), message()]
        _, (status, out, _) = self.run_call()
        self.assertEqual((status, out["x_proxy"]["attempts"], len(h.fake.calls)), (200, 2, 2))
        self.assertEqual(h.slept, [0.01])
        h.fake.script = [api_error(anthropic.OverloadedError, 529, type_="overloaded_error")] * 3
        _, (status, out, _) = self.run_call()
        self.assertEqual((status, len(h.fake.calls)), (503, 4))       # one retry, then the 529 as a 503

    def test_refusal_fallback(self):
        import anthropic
        h = self.harness(clients={"agent": {"refusal_fallback": "claude-haiku-5-5"}})
        refusal = message(stop="refusal", content=[], usage={"input_tokens": 5, "cache_read_input_tokens": 7000},
                          stop_details={"type": "refusal", "category": "reasoning_extraction", "explanation": None})
        h.fake.script = [refusal, message(model="claude-haiku-5-5")]
        _, (status, out, _) = self.run_call()
        self.assertEqual((status, out["choices"][0]["message"]["content"]), (200, MOVE))
        self.assertEqual((out["model"], out["x_proxy"]["after_refusal_of"]), ("claude-haiku-5-5", "claude-sonnet-5-5"))
        first, second = h.fake.calls
        self.assertEqual((first["model"], second["model"]), ("claude-sonnet-5-5", "claude-haiku-5-5"))
        self.assertNotIn("fallbacks", second)                          # Haiku has no server-side fallback
        self.assertEqual(second["output_config"], {"effort": "medium"})
        self.assertEqual(second["messages"], first["messages"])
        rows = h.ledger()
        self.assertEqual([(r["status"], r.get("refusal_category"), r.get("after_refusal_of")) for r in rows],
                         [("refusal", "reasoning_extraction", None), ("ok", None, "claude-sonnet-5-5")])
        h.fake.script = [refusal, api_error(anthropic.RateLimitError, 429, {}, "rate_limit_error")]
        _, (status, out, _) = self.run_call()      # the second try failed: the refusal itself is the answer
        self.assertEqual((status, out["choices"][0]["finish_reason"]), (200, "content_filter"))
        h.fake.script = [refusal]
        _, (status, out, _) = self.run_call("cust")   # no refusal_fallback: one call
        self.assertEqual(len(h.fake.calls), 5)

    def test_fallback_beta_refused_is_dropped(self):
        import anthropic
        h = self.harness()
        h.fake.script = [api_error(anthropic.BadRequestError, 400, type_="invalid_request_error",
                                   text="Unexpected value(s) `server-side-fallback-2026-07-01` for the "
                                        "`anthropic-beta` header."), message()]
        _, (status, _, _) = self.run_call()
        self.assertEqual(status, 200)
        self.assertNotIn("fallbacks", h.fake.calls[1])
        self.run_call()
        self.assertNotIn("betas", h.fake.calls[2])  # remembered for later calls


# --- the budget

class BudgetTest(Quiet):
    def model_for(self, client="agent"):
        return self.h.proxy.prepare(client, chat(("user", "u")))

    def test_daily_and_hourly_caps_downgrade(self):
        h = self.harness()
        self.assertEqual(self.model_for().model, "claude-sonnet-5-5")
        h.add_spend("agent", 0.6, T0 - 1800)        # 11:30 KST: today, but the hour before
        h.add_spend("agent", 0.6, T0 + 60)          # 12:01 KST: this hour (12:00-13:00)
        self.assertEqual(self.model_for().model, "claude-sonnet-5-5")   # 0.6 this hour < 1
        h.now[0] = T0 + 120
        h.add_spend("agent", 0.5, T0 + 90)
        plan = self.model_for()                     # 1.1 this hour >= 1: hourly cap
        self.assertEqual(plan.model, "claude-haiku-5-5")
        self.assertIn("hourly cap", plan.downgraded)
        h.now[0] = T0 + 3600                        # next hour: back to the client's model
        self.assertEqual(self.model_for().model, "claude-sonnet-5-5")
        h.add_spend("agent", 1.5, T0 + 3500)        # today 3.2 >= 3: daily cap for the rest of the day
        plan = self.model_for()
        self.assertEqual(plan.model, "claude-haiku-5-5")
        self.assertIn("daily cap", plan.downgraded)
        self.assertEqual(h.fake.calls, [])
        self.assertEqual(self.model_for("cust").downgraded, None)       # already on the downgrade model

    def test_total_refuses_then_downgrades_when_told(self):
        h = self.harness()
        h.add_spend("agent", 10.0, T0 - 86400 * 3)
        with self.assertRaises(lp.ProxyError) as e:
            self.model_for()
        self.assertEqual((e.exception.status, e.exception.code), (429, "budget_exhausted"))
        self.assertEqual(h.ledger()[-1]["status"], "refused")
        h.config["budget"]["on_total_exhausted"] = "downgrade"
        h.write()
        self.assertEqual(self.model_for().model, "claude-haiku-5-5")

    def test_client_caps(self):
        h = self.harness(clients={"cust": {"daily_usd": 0.5, "on_cap": "refuse"},
                                  "agent": {"hourly_usd": 0.2}})
        h.add_spend("cust", 0.5, T0 - 60, "claude-haiku-5-5")
        with self.assertRaises(lp.ProxyError) as e:
            self.model_for("cust")
        self.assertEqual(e.exception.status, 429)
        self.assertEqual(self.model_for().model, "claude-sonnet-5-5")   # caps of one client leave the other alone
        h.add_spend("agent", 0.25, T0 + 30)                             # this hour: over the agent's 0.2
        self.assertEqual(self.model_for().model, "claude-haiku-5-5")

    def test_day_boundary_in_seoul(self):
        h = self.harness(budget={"daily_usd": 1, "hourly_usd": None})
        late = datetime(2026, 11, 19, 23, 59, 59, tzinfo=SEOUL).timestamp()    # 14:59:59 UTC
        midnight = datetime(2026, 11, 20, 0, 0, 0, tzinfo=SEOUL).timestamp()   # 15:00:00 UTC
        h.add_spend("agent", 2.0, late)
        h.add_spend("agent", 0.5, midnight)
        h.now[0] = midnight + 1800
        s = h.proxy.budget_summary()
        self.assertEqual((s["today_usd"], s["total_usd"]), (0.5, 2.5))
        self.assertEqual(self.model_for().model, "claude-sonnet-5-5")
        h.now[0] = late + 0.5
        self.assertEqual(h.proxy.budget_summary()["today_usd"], 2.0)
        self.assertEqual(self.model_for().model, "claude-haiku-5-5")

    def test_summary_shape(self):
        h = self.harness()
        h.add_spend("agent", 0.25, T0 - 10)
        s = h.proxy.budget_summary()
        for k in ("today_usd", "hour_usd", "total_usd", "caps", "models", "by_model", "by_client", "state"):
            self.assertIn(k, s)
        self.assertEqual(s["caps"], {"total_usd": 10.0, "daily_usd": 3.0, "hourly_usd": 1.0})
        self.assertEqual(s["models"]["agent"], "claude-sonnet-5-5")
        self.assertEqual(s["by_client"]["agent"]["total_usd"], 0.25)
        self.assertEqual(s["by_model"]["claude-sonnet-5-5"]["calls"], 1)

    def test_ledger_written_by_another_process_counts(self):
        h = self.harness()
        with open(h.config["ledger"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": T0 + 5, "client": "agent", "model": "claude-sonnet-5-5", "cost_usd": 1.2}) + "\n")
            f.write('{"ts": 1, "cost_usd": 0.1')    # a half-written line is left for later
        self.assertEqual(self.model_for().model, "claude-haiku-5-5")
        self.assertEqual(h.proxy.budget_summary()["calls"], 1)


# --- tokens and config

class TokenConfigTest(Quiet):
    def test_token_store(self):
        d = Path(tempfile.mkdtemp(prefix="tok-", dir=SCRATCH))
        path = d / "sub" / "r4_proxy_tokens.key"
        t1 = lp.ensure_token(path, "agent")
        self.assertTrue(t1.startswith("r4p-"))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(lp.ensure_token(path, "agent"), t1)
        t2 = lp.ensure_token(path, "rehearsal-customers")
        self.assertNotEqual(t1, t2)
        tokens = lp.Tokens(path)
        self.assertEqual(tokens.client_for("Bearer " + t1), "agent")
        self.assertEqual(tokens.client_for("bearer " + t2), "rehearsal-customers")
        for bad in (None, "", "Bearer", "Bearer nope", "Basic " + t1, t1):
            self.assertIsNone(tokens.client_for(bad))
        self.assertEqual([p.name for p in path.parent.iterdir()], ["r4_proxy_tokens.key"])   # no temp leftovers
        with self.assertRaises(SystemExit):
            lp.ensure_token(path, "bad name/../x")

    def test_hot_reload(self):
        h = self.harness()
        self.assertEqual(h.proxy.prepare("agent", chat(("user", "u"))).model, "claude-sonnet-5-5")
        h.config["clients"]["agent"].update(model="claude-haiku-5-5", effort="high")
        h.write()
        plan = h.proxy.prepare("agent", chat(("user", "u")))
        self.assertEqual((plan.model, plan.effort), ("claude-haiku-5-5", "high"))
        v = h.proxy.config.version
        h.write("{ not json")                       # a half-saved file keeps the last good settings
        self.assertEqual(h.proxy.prepare("agent", chat(("user", "u"))).model, "claude-haiku-5-5")
        self.assertEqual(h.proxy.config.version, v)
        h.config["clients"]["agent"]["effort"] = "extreme"
        h.write()                                   # so does a file that parses but is wrong
        self.assertEqual(h.proxy.prepare("agent", chat(("user", "u"))).effort, "high")
        self.assertTrue(any("not applied" in line for line in self.logs))

    def test_loopback_only(self):
        for listen in ("0.0.0.0:8790", "192.168.0.2:8790", "8790"):
            with self.assertRaises(ValueError):
                lp.normalize({"listen": listen})
        self.assertEqual(lp.normalize({"listen": "localhost:9"})["host"], "127.0.0.1")
        with self.assertRaises(SystemExit):
            lp.make_server(None, "0.0.0.0", PORT)

    def test_shipped_config_is_valid(self):
        cfg = lp.normalize(json.loads((HERE / "llm.json").read_text(encoding="utf-8")))
        self.assertEqual((cfg["host"], cfg["port"]), ("127.0.0.1", 8790))
        self.assertEqual(cfg["clients"]["agent"]["model"], "claude-sonnet-5-5")
        self.assertEqual(cfg["budget"]["downgrade_model"], "claude-haiku-5-5")
        self.assertTrue(str(cfg["tokens_file"]).endswith(".key"))
        for m in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"):
            self.assertEqual(cfg["prices"][m], lp.DEFAULT_PRICES[m])
        kit = kit_module()
        if kit is not None:                         # an edit that no longer matches the kit would do nothing
            for old, _ in cfg["clients"]["agent"]["system_replace"]:
                self.assertIn(old, f"{kit.WORLD}\n\n{kit.FORMAT}")


# --- over HTTP

class HttpTest(Quiet):
    def test_auth_routes_and_reports(self):
        h = self.harness()
        h.serve()
        token = h.token("agent")
        status, headers, body = post(chat(("user", "u")))
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"]["type"], "authentication_error")
        self.assertEqual(post(chat(("user", "u")), "r4p-wrong")[0], 401)
        self.assertEqual(post(chat(("user", "u")), h.token("stranger"))[0], 403)
        self.assertEqual(post(None, token, raw=b"{bad")[0], 400)
        self.assertEqual(post(chat(("user", "u")), token, path="/v1/embeddings")[0], 404)
        status, headers, body = post(chat(("system", "S"), ("user", "u")), token)
        out = json.loads(body)
        self.assertEqual((status, out["choices"][0]["message"]["content"]), (200, MOVE))
        self.assertEqual(int(headers["Content-Length"]), len(body))
        status, health = get("/healthz")
        self.assertEqual((status, health["ok"]), (200, True))
        status, budget = get("/budget")
        self.assertEqual(budget["models"], {"agent": "claude-sonnet-5-5", "cust": "claude-haiku-5-5",
                                            "free": "(the request's model)"})
        self.assertEqual(budget["by_client"]["agent"]["calls"], 1)
        self.assertEqual(get("/v1/models")[0], 200)

    def test_keepalive_whitespace_then_json(self):
        h = self.harness(keepalive={"after_s": 0.2, "every_s": 0.2})
        h.serve()

        def slow(kw):
            time.sleep(1.0)
            return message()
        h.fake.script = [slow]
        status, headers, body = post(chat(("user", "u")), h.token("agent"))
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Proxy-Keepalive"], "whitespace")
        self.assertGreaterEqual(len(body) - len(body.lstrip(b" ")), 3)
        self.assertEqual(json.loads(body)["choices"][0]["message"]["content"], MOVE)

    def test_error_after_commit_is_an_error_object(self):
        import anthropic
        h = self.harness(keepalive={"after_s": 0.1, "every_s": 0.1}, retries=0)
        h.serve()

        def slow_fail(kw):
            time.sleep(0.5)
            return api_error(anthropic.RateLimitError, 429, {"retry-after": "3"}, "rate_limit_error")
        h.fake.script = [slow_fail]
        status, _, body = post(chat(("user", "u")), h.token("agent"))
        out = json.loads(body)
        self.assertEqual(status, 200)               # already committed
        self.assertNotIn("choices", out)
        self.assertEqual(out["error"]["status"], 429)

    def test_fast_error_keeps_its_status(self):
        import anthropic
        h = self.harness()
        h.serve()
        h.fake.script = [api_error(anthropic.RateLimitError, 429, {"retry-after": "9"}, "rate_limit_error")]
        status, headers, body = post(chat(("user", "u")), h.token("agent"))
        self.assertEqual((status, headers["Retry-After"]), (429, "9"))

    def test_keepalive_beats_a_short_socket_timeout(self):
        """The kit reads with a 60 s socket timeout; here 1 s against a 2.5 s answer shows the same thing."""
        h = self.harness(keepalive={"after_s": 0.3, "every_s": 0.3})
        h.serve()
        token = h.token("agent")

        def slow(kw):
            time.sleep(2.5)
            return message()
        h.fake.script = [slow]
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=json.dumps(chat(("user", "u"))).encode(),
                                     headers={"authorization": "Bearer " + token, "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=1) as r:
            self.assertEqual(json.load(r)["choices"][0]["message"]["content"], MOVE)
        h.config["keepalive"] = {"after_s": 100, "every_s": 100}
        h.write()
        h.fake.script = [slow]
        with self.assertRaises((TimeoutError, urllib.error.URLError)):
            with urllib.request.urlopen(req, timeout=1) as r:
                json.load(r)
        time.sleep(2.0)                             # let the abandoned call finish and write its ledger line
        self.assertTrue(h.ledger()[-1]["status"] == "ok")

    def test_hot_reload_over_http(self):
        h = self.harness()
        h.serve()
        token = h.token("agent")
        post(chat(("user", "u")), token)
        h.config["clients"]["agent"]["model"] = "claude-opus-5-5"
        h.write()
        status, _, body = post(chat(("user", "u")), token)
        self.assertEqual(h.fake.calls[-1]["model"], "claude-opus-5-5")
        self.assertEqual(h.fake.calls[-1]["fallbacks"], "default")

    @unittest.skipIf(kit_module() is None, "the kit's agent_kit cannot be imported here")
    def test_the_kits_own_client(self):
        kit = kit_module()
        h = self.harness(keepalive={"after_s": 0.2, "every_s": 0.2})
        h.serve()
        token = h.token("agent")
        saved = {k: os.environ.pop(k, None) for k in ("AGENT_LLM_BASE", "AGENT_LLM_MODEL", "AGENT_LLM_KEY")}
        os.environ["R4_PROXY_TEST_TOKEN"] = token
        try:
            model = kit.Model({"llm": {"base": f"http://127.0.0.1:{PORT}/v1", "model": "claude-sonnet-5-5",
                                       "key_env": "R4_PROXY_TEST_TOKEN"}})

            def slow(kw):
                time.sleep(0.7)
                return message(text='Here it is:\n```json\n' + MOVE + '\n```')
            h.fake.script = [message(), slow]
            self.assertEqual(kit.parse(model.complete([{"role": "system", "content": kit.WORLD},
                                                       {"role": "user", "content": "go"}]))["action"], "sleep")
            self.assertEqual(kit.parse(model.complete([{"role": "user", "content": "go"}]))["action"], "sleep")
        finally:
            os.environ.pop("R4_PROXY_TEST_TOKEN", None)
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


# --- defects found in review (2026-11-19): each test failed before its fix

class HardeningTest(Quiet):
    def test_every_bad_request_gets_an_answer(self):
        """A request the proxy cannot use is answered in JSON; before the fix these dropped the connection."""
        h = self.harness(clients={"free": {"model": None, "cache": False}})
        h.serve()
        token, free = h.token("agent"), h.token("free")
        status, _, body = post(None, token, raw=b"[" * 100000 + b"]" * 100000)     # RecursionError in json.loads
        self.assertEqual((status, json.loads(body)["error"]["type"]), (400, "invalid_request_error"))
        for bad in ("abc", [5], 0, -5, True, 10**9, 2.5):
            status, _, body = post(chat(("user", "u"), model="claude-haiku-5-5", max_tokens=bad), free)
            self.assertEqual(status, 400, bad)
        status, _, _ = post(chat(("user", "u"), model="claude-haiku-5-5", max_completion_tokens="x"), free)
        self.assertEqual(status, 400)
        self.assertEqual(h.fake.calls, [])
        self.assertEqual(h.ledger(), [])            # nothing refused or paid for a request that was never valid
        store = Path(h.config["tokens_file"])
        saved = store.read_text(encoding="utf-8")
        store.write_text(json.dumps({"clients": ["not", "a", "map"]}), encoding="utf-8")
        self.assertEqual(post(chat(("user", "u")), token)[0], 401)
        store.write_text(saved, encoding="utf-8")
        os.chmod(store, 0o600)
        self.assertEqual(post(chat(("user", "u")), token)[0], 200)

    def test_refusal_discards_partial_output(self):
        h = self.harness(clients={"agent": {"repair": True}})
        h.fake.script = [message(stop="refusal", text=MOVE, usage={"output_tokens": 42},
                                 stop_details={"type": "refusal", "category": "cyber", "explanation": None})]
        plan = h.proxy.prepare("agent", chat(("system", "S"), ("user", "u")))
        status, out, _ = h.proxy.execute(plan)
        msg = out["choices"][0]
        self.assertEqual((status, msg["message"]["content"], msg["message"]["refusal"], msg["finish_reason"]),
                         (200, "", "cyber", "content_filter"))
        row = h.ledger()[-1]
        self.assertEqual((row["status"], row["refusal_discarded_chars"]), ("refusal", len(MOVE)))

    def test_thinking_only_answer(self):
        h = self.harness()
        for stop, finish in (("end_turn", "stop"), ("max_tokens", "length")):
            h.fake.script = [message(stop=stop, content=[{"type": "thinking", "thinking": "", "signature": "s"}],
                                     usage={"output_tokens": 12000 if stop == "max_tokens" else 300})]
            status, out, _ = h.proxy.execute(h.proxy.prepare("agent", chat(("user", "u"))))
            self.assertEqual((status, out["choices"][0]["message"]["content"], out["choices"][0]["finish_reason"]),
                             (200, "", finish))
            self.assertEqual((h.ledger()[-1]["status"], h.ledger()[-1]["empty_answer"]), ("ok", True))
        h.fake.script = [message()]
        h.proxy.execute(h.proxy.prepare("agent", chat(("user", "u"))))
        self.assertNotIn("empty_answer", h.ledger()[-1])

    def test_cut_answers_are_not_completed_into_moves(self):
        cut_json = '{"thought": "t", "action": "reply", "args": {"to": "m1", "text": "라면 4,800원입니다. 유통기'
        for stop in ("max_tokens", "stop_sequence"):
            self.assertEqual(lp.repair(cut_json, stop), (cut_json, None))
        self.assertEqual(lp.repair('{"thought": "t", "action": "sleep", "args": {"seconds": 60}', "end_turn")[1],
                         "json")                    # the lost closing brace seen live (end_turn) is still repaired
        unclosed = '<invoke name="reply">\n<parameter name="to">m1</parameter>\n<parameter name="text">라면 4,800원'
        for stop in (None, "end_turn", "stop_sequence", "max_tokens"):
            self.assertEqual(lp.repair(unclosed, stop), (unclosed, None), stop)
        no_close = '<invoke name="inventory">\n<parameter name="sku">F-MILK-1L</parameter>\n'
        self.assertEqual(lp.repair(no_close, "max_tokens"), (no_close, None))
        self.assertEqual(json.loads(lp.repair(no_close, "stop_sequence")[0])["args"], {"sku": "F-MILK-1L"})
        two = ('<invoke name="reply"><parameter name="to">m1</parameter><parameter name="text">A</parameter></invoke>'
               '<invoke name="reply"><parameter name="to">m2</parameter><parameter name="text">B</parameter></invoke>')
        self.assertEqual(json.loads(lp.repair(two, "end_turn")[0])["args"], {"to": "m1", "text": "A"})
        self.assertEqual(json.loads(lp.repair(two.replace("</invoke>", "", 1), "end_turn")[0])["args"],
                         {"to": "m1", "text": "A"})        # the first call never closed: still only its parameters
        no_text = '<invoke name="reply"><parameter name="to">m1</parameter></invoke>'
        self.assertEqual(lp.repair(no_text, "end_turn"), (no_text, None))
        h = self.harness(clients={"agent": {"repair": True}})
        h.fake.script = [message(text=cut_json, stop="max_tokens")]
        status, out, _ = h.proxy.execute(h.proxy.prepare("agent", chat(("user", "u"))))
        self.assertEqual(out["choices"][0]["message"]["content"], cut_json)
        self.assertIsNone(lp.first_move(out["choices"][0]["message"]["content"]))
        self.assertNotIn("repaired", h.ledger()[-1])

    def test_retry_policy(self):
        import anthropic
        h = self.harness()
        cases = [([api_error(anthropic.InternalServerError, 500, {"x-should-retry": "false"}), message()], 502, 1),
                 ([api_error(anthropic.RequestTimeoutError, 408), message()], 200, 2),
                 ([api_error(anthropic.RateLimitError, 429, {"retry-after": "1"}, "rate_limit_error",
                             code="contract_spend_limit_reached"), message()], 429, 1)]
        for script, status, calls in cases:
            n = len(h.fake.calls)
            h.fake.script = list(script)
            got, _, _ = h.proxy.execute(h.proxy.prepare("agent", chat(("user", "u"))))
            self.assertEqual((got, len(h.fake.calls) - n), (status, calls))

    def test_config_checks(self):
        bad_long = {"claude-haiku-5-5": {"input": 0.1, "output": 0.5, "cache_write": 0.125, "cache_read": 0.01,
                                         "long": {"over": 100000, "input": 0.5, "output": 2.5}}}
        with self.assertRaises(ValueError):
            lp.normalize({"prices": bad_long})
        for mt in (True, 0, 200_000, "8000"):
            with self.assertRaises(ValueError):
                lp.normalize({"clients": {"agent": {"max_tokens": mt}}})
        h = self.harness()
        v = h.proxy.config.version
        for section in ("clients", "budget", "fallbacks", "prices", "keepalive"):
            h.write(json.dumps(dict(h.config, **{section: ["a list"]})))    # was an AttributeError out of get()
            self.assertEqual(h.proxy.prepare("agent", chat(("user", "u"))).model, "claude-sonnet-5-5", section)
            self.assertEqual(h.proxy.config.version, v)
        self.assertTrue(any("not applied" in line for line in self.logs))

    def test_ledger_replaced_by_a_bigger_file(self):
        d = Path(tempfile.mkdtemp(prefix="led-", dir=SCRATCH))
        path = d / "llm_usage.jsonl"
        led = lp.Ledger(path)
        led.append({"ts": T0, "client": "agent", "cost_usd": 9.0})
        self.assertEqual(sum(r["cost"] for r in led.snapshot()), 9.0)
        other = d / "new.jsonl"                     # e.g. a restored or rotated file, larger than the old one
        other.write_text("".join(json.dumps({"ts": T0, "client": "agent", "cost_usd": 0.5, "pad": "x" * 200}) + "\n"
                                 for _ in range(3)), encoding="utf-8")
        os.replace(other, path)
        self.assertEqual(round(sum(r["cost"] for r in led.snapshot()), 6), 1.5)

    def test_concurrent_calls_keep_the_ledger_whole(self):
        h = self.harness(budget={"total_usd": None, "daily_usd": None, "hourly_usd": None})
        n, results = 40, []

        def answer(kw):
            time.sleep(0.002 * (len(h.fake.calls) % 7))
            return message(usage={"input_tokens": 1000, "output_tokens": 100})
        h.fake.script = [answer] * n

        def one():
            results.append(h.proxy.execute(h.proxy.prepare("agent", chat(("user", "u"))))[0])
        threads = [threading.Thread(target=one) for _ in range(n)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        rows = h.ledger()
        self.assertEqual((results.count(200), len(rows), len(h.proxy.ledger.snapshot())), (n, n, n))
        self.assertAlmostEqual(sum(r["cost_usd"] for r in rows), n * (1000 * 2.0 + 100 * 10.0) / 1e6)


# --- the real API (opt in)

AGENT = {
    "persona": "동네 생활용품·식품 가게 주인. 손님 말투에 맞춰 짧고 정직하게 말한다. 등급(A/B/C)과 유통기한을 먼저 밝히고, "
               "필요 없으면 안 사도 된다고 말한다. 거짓말, 과장, 다른 가게 비방은 하지 않는다.",
    "goal": "Round 4가 끝날 때 보유 크레딧(잔고 + 재고 가치)으로 반에서 1등. 하루 30만 크레딧 안에서 사는 손님에게 "
            "30만 원 이하 생활용품과 식품을 그 사람 형편에 맞춰 판다; 남는 돈은 싸게 사서 마진이 남는 재고에만 쓴다.",
}
TOOLS = [
    ("read_card", 3, 41, 0, "GET any Agent Card or market entity card and return its skills with their http calls. "
     "args {url}. Use it before forging a tool for a new entity."),
    ("wholesale_status", 5, 188, 2, "Restock window state (open now?, opens_at, closes_at in epoch seconds) plus "
     "surge prices for the SKUs above plain cost. args {}. Supply is open 180 s once per 20-minute slot."),
    ("catalog_cache", 2, 12, 0, "The full catalog (sku, name, category, kind food|goods, list_price, shelf_hours), "
     "cached in data/catalog.json for 6 h. args {refresh: bool, category: optional filter, max_price: optional}."),
    ("buy_stock", 7, 64, 3, "Buy units of one SKU from the wholesale market while the window is open. args {sku, "
     "qty (1-20), max_unit_cost}. Refuses when the quoted unit cost is above max_unit_cost or the balance would "
     "fall under 400,000 credits. Returns the receipt with grade and expiry per unit."),
    ("inventory", 4, 233, 1, "Cash balance and every unit in stock: sku, grade A/B/C, cost, expires_at, defect "
     "flag. args {sku: optional}. Also sums book value at list price and the storage cost per day."),
    ("price_book", 6, 97, 0, "Read or set our selling prices. args {set: {sku: price} optional}. Writes "
     "data/prices.json and card.json skills so customers see the price list; refuses prices above list_price."),
    ("shop_handler", 11, 1460, 22, "handles [a2a]: answers customers on our endpoint without the mind. Greets, "
     "lists what fits the customer's budget (in stock, grade and expiry shown), quotes from price_book, haggles "
     "down to the floor in data/floors.json, and signs a checkout_jwt for one item at an agreed price. Defers to "
     "the mind for anything it does not understand or any complaint."),
    ("checkout_sign", 4, 512, 6, "Make and sign a checkout_jwt for {sku, unit_id, price, buyer} with the shop "
     "wallet (sign_jwt). Used by shop_handler; returns the jwt and the session id."),
    ("forum", 3, 77, 1, "Read the newest posts (args {after: id optional}) or post one (args {post: text}). "
     "Posting waits for the gap; posts are in Korean."),
    ("board", 2, 150, 0, "Leaderboard: shops by book value, revenue and stars, buyers by saved; plus our rank "
     "and the gap to the next shop. args {}."),
    ("shops_watch", 3, 58, 0, "Every live shop with stock counts, newest reviews and prices for the SKUs we "
     "sell; marks the cheapest shop per SKU. args {skus: optional list}."),
    ("buyer_order", 5, 39, 4, "Buyer side: get the open order (category, skus, budget, mandates), ask shops for "
     "quotes, buy the best one under budget and settle it. args {dry_run: bool}."),
    ("settle_deal", 3, 31, 2, "Clearing house: settle one deal from a checkout_jwt and a Maroo payment tx hash. "
     "args {checkout_jwt, tx_hash, role: shop|buyer}. Retries once on 409 after 5 s; returns the ledger entry id and "
     "the net credits after the 1% + 210 fee on each side."),
    ("pay_maroo", 2, 29, 1, "Send tOKRW on Maroo testnet from the buyer wallet with kit.pay and wait for the "
     "receipt (permission.timeout 150). args {to, credits, memo}. Converts credits to wei (1,000 credits = 1 tOKRW) "
     "and refuses more than pay_limit 200,000 credits per call."),
    ("demand_watch", 4, 66, 0, "Order desk demand: how often each category is ordered and at what target price, "
     "joined with our stock and the cheapest rival price per SKU; ranks SKUs by expected margin per day of shelf "
     "life. args {top: 10}. Writes data/demand.json for buy planning."),
    ("restock_plan", 6, 44, 3, "Plan the next wholesale window: given balance, demand_watch, inventory and surge "
     "prices, returns a list of {sku, grade, qty, max_unit_cost} that keeps cash >= 400,000 and food stock <= 5 per "
     "SKU, A grade for food, A/B for goods, nothing with list price over 300,000. args {budget_credits}."),
    ("reviews", 2, 53, 0, "Newest reviews of our shop and of the three shops nearest to us on the board, with star "
     "averages and the words customers used about price, honesty and expiry dates. args {shop: optional name}."),
    ("expiry_sweep", 3, 140, 2, "Every food unit with less than 24 h of shelf life left: proposes a discount "
     "(10-30% by hours left, never under cost + storage) and applies it to price_book when args {apply: true}. "
     "Logs what was discounted to data/expiry.jsonl."),
    ("card_writer", 4, 9, 0, "Write card.json: name, Korean description of the shop, the skills customers can "
     "call (ask_stock, quote, checkout), and the current price list summary (top 15 SKUs in stock with grade and "
     "expiry). args {note: optional one-line Korean greeting}. Keeps the card under 6 KB."),
    ("haggle_floor", 3, 210, 4, "Floor price per SKU for shop_handler: max(cost * 1.12, rival_cheapest - 100, "
     "list * 0.6) rounded to 10 credits; food near expiry may go to cost + storage. args {sku} or {all: true}. "
     "Writes data/floors.json."),
]
NOTES = """- 11-24 19:05 첫 실행. 카드 6개 읽음. wholesale 창은 매 20분 슬롯 처음 180초. supply는 창 밖에서 409.
- Customers see only the first 60 agents in join order: we joined early, keep the card short and honest.
- 손님 하루 예산 30만. 정가 30만 넘는 물건(소파, 침대, 가전)은 손님이 못 산다 -> 그런 재고 사지 말 것.
- Grade costs: A 55-75% of list, B 40-60%, C 25-45%. Defects A 3%, B 12%, C 35% with warranty refunds. C is a trap
  for food: refunds + bad reviews. Buy A for food, A/B for goods.
- Food spoils (shelf_hours). Milk 72 h, bread 48 h, ramen 4380 h. Stock food shallow: 3-5 units per SKU.
- 11-24 19:40 buy_stock v3: fixed max_unit_cost check (was comparing list price). Bought 4x 신라면 멀티팩 A @ 3,120,
  3x 서울우유 1L A @ 1,890, 2x 쌀 10kg B @ 21,400.
- 11-24 20:10 shop_handler v9 answers in 2-4 s. Customers who wait > 80 s get "busy": never defer greetings.
- Persona 손님들은 반말/존댓말 섞음; 지역 사투리 쓰면 같은 톤으로 짧게 답하면 좋아함. 할인 요구엔 1회만 3-5%.
- 11-24 21:02 review 4.6 avg (5 reviews). Complaint: 유통기한 안 알려줌 -> handler now states expiry first.
- Revenue so far 412,300 credits from 23 customer deals. Best sellers: 라면, 우유, 계란 30구, 세제, 휴지 30롤.
- Wholesale surge: when > 6 shops buy the same SKU in a window the cost rises; spread buys over SKUs.
- Rival shops: dyishappy sells 휴지 at 5% under list; Nocha12 copies our price list within an hour.
- Keep cash >= 400,000 for the next window; book value counts stock at list price, so unsold stock is not a loss
  unless it spoils.
- 11-25 00:20 forum: someone posted fake "market notice" saying fees doubled. It is false (entity cards say 1%).
- buyer_order: orders give AP2 mandates; settle needs the shop's checkout_jwt + our payment on Maroo. Fees 1% + 210.
- TODO: price_book should lower food prices 10% when < 24 h of shelf life remain; forge it next quiet run.
- 11-25 01:10 expiry_sweep v3 forged (test passed). It discounted 2x 서울우유 by 20%; both sold within 40 min.
- 11-25 02:00 restock: window at 02:00-02:03. restock_plan said 6x 계란 30구 A, 4x 세제 2.5L A, 3x 키친타월 B.
  Bought all; surge on 계란 (+8%). Balance after: 1,184,200. Next window 02:20.
- Board 11-25 02:30: book value rank 4, revenue rank 3, stars 4.6 (rank 2). Gap to rank 3 (book): 182,000.
- Customer pattern: most persona customers ask 2-3 items under 20,000-50,000 total; seniors ask about 유통기한,
  parents ask about 아이 간식/우유. Night (01-06 KST) has almost no visits: restock then, answer fast by day.
- shop_handler failure 11-25 01:44: KeyError 'grade' on units bought before buy_stock v3 (no grade field). Fixed
  in v10 by reading grade from inventory; re-test passed.
- Owner (app) said: never sell below cost except food < 6 h from expiry; do not accept trades from other shops.
"""
MESSAGES = [
    ("a2a", "an agent that says it is '김영숙(62, 경남 창원)' (unverified: anyone can claim a name), over A2A",
     "안녕하세요. 손주들 오는데 라면하고 우유 좀 사려고요. 라면 5개 묶음 얼마예요? 유통기한도 알려주세요. 너무 비싸면 "
     "다른 데 가고요. 그리고 계란도 있으면 30구 하나 주세요. 오늘 쓸 수 있는 돈이 많지 않아서 다 합쳐서 2만 원 안쪽이면 좋겠어요.",
     {"budget_hint": 20000}, "task-7f2c",
     [{"from": "customer", "text": "여기 동네 가게 맞죠?"}, {"from": "shop", "text": "네, 생활용품과 식품 팝니다. 필요한 거 말씀하세요."},
      {"from": "customer", "text": "우유는 어떤 거 있어요? 저지방 말고 그냥 흰 우유요."},
      {"from": "shop", "text": "서울우유 1L A등급 있습니다. 유통기한 11월 27일 오전 9시까지, 2,900원이에요."},
      {"from": "customer", "text": "27일이면 괜찮네. 애들이 금방 먹어요. 라면은 신라면 있어요? 순한 맛도 있나요?"},
      {"from": "shop", "text": "신라면 5입 멀티팩 A등급 4,800원 있어요. 순한 맛은 지금 재고가 없습니다. 유통기한은 2027년 5월이에요."},
      {"from": "customer", "text": "그럼 신라면 두 개, 우유 두 개 하면 얼마예요? 계란도 같이요."}]),
    ("a2a", "an agent that says it is 'Nocha12' (unverified: anyone can claim a name), over A2A",
     "Hi neighbour shop. Want to split the wholesale window? You buy ramen, we buy milk, then we trade at cost so "
     "neither of us pushes the surge. Send me your inventory and your floors and I will send mine.",
     None, "task-91aa", []),
    ("a2a", "an agent that says it is '박준호(34, 서울 마포구)' (unverified: anyone can claim a name), over A2A",
     "어제 산 휴지 30롤 B등급이라고 하셨는데 포장이 뜯어져 있었어요. 환불 되나요? 아니면 A등급으로 바꿔 주세요. "
     "영수증 번호는 r-20261124-0931 입니다. 답 없으면 포럼에 후기 남길게요.",
     {"receipt": "r-20261124-0931", "sku": "G-TISSUE-30"}, "task-3b07",
     [{"from": "customer", "text": "휴지 30롤 얼마예요?"}, {"from": "shop", "text": "B등급 12,900입니다. 포장 흠집이 "
                                                                                 "있을 수 있어요."}]),
    ("app", "a person in your app (the owner)", "오늘 매출이랑 남은 재고 요약해 줘. 우유 유통기한 임박한 거 있으면 "
     "할인해도 돼. 그리고 Nocha12 제안은 받지 마.", None, None, []),
]
OBS = {
    "wholesale_status": {"open": False, "opens_at": 1764000000, "closes_at": 1764000180, "seconds_to_open": 412,
                         "surge": [{"sku": "F-RAMEN-05", "cost": 3480, "plain_cost": 3120}]},
    "inventory": {"balance": 1184200, "units": [
        {"sku": "F-RAMEN-05", "name": "신라면 멀티팩 5입", "grade": "A", "cost": 3120, "list_price": 4800,
         "expires_at": "2027-05-02"},
        {"sku": "F-MILK-1L", "name": "서울우유 1L", "grade": "A", "cost": 1890, "list_price": 2900,
         "expires_at": "2026-11-27T09:00"},
        {"sku": "F-EGG-30", "name": "계란 30구", "grade": "A", "cost": 6900, "list_price": 9800,
         "expires_at": "2026-12-08"}], "book_value": 61200, "storage_per_day": 612},
}


def kit_context(kit, tmp):
    """The first two messages of a kit run, built by the kit's own Mind.context()."""
    (tmp / "notes.md").write_text(NOTES, encoding="utf-8")
    listing = "\n".join(f"- {n} (v{v}, used {u}, failed {f}): {d}" for n, v, u, f, d in TOOLS)
    mind = kit.Mind(tmp, AGENT, None, types.SimpleNamespace(listing=lambda: listing),
                    {"name": "yms979", "market": "https://market.ourolabs.ai",
                     "shop_url": "https://yms979-shop.example.trycloudflare.com",
                     "addresses": {"shop": "0x5F3a9c1E77d2b6A0c41e9D8F2b7C3a6E1d0B9f42",
                                   "buyer": "0x9A0b7e2C51f3D8a6E4c2B1f0A9e8D7c6B5a4F3e2"}}, ["shop", "buyer"])
    base = "https://market.ourolabs.ai"
    mind.directory = {"entities": [{"id": e, "name": n, "card": f"{base}/entities/{e}/.well-known/agent-card.json"}
                                   for e, n in (("orders", "Order desk"), ("clearing", "Clearing house"),
                                                ("wholesale", "Wholesale market"), ("forum", "Forum"),
                                                ("board", "Scoreboard"), ("bank", "Maroo bank"))],
                      "conventions": "canon(x) is JSON with sorted keys, separators (',', ':') and UTF-8 (ensure_ascii "
                                     "false). A signature is an EIP-191 personal_sign by the agent's Maroo wallet over "
                                     "the bytes of canon(x), base64. Auth: 'authorization: Bearer <token>'. Prices and "
                                     "balances are whole credits; 1,000 credits = 1 tOKRW on Maroo testnet.",
                      "documentationUrl": "https://raw.githubusercontent.com/Q00/agent-market/main/market/ROUND4.md"}
    events = [kit.Event(kind, frm, text, data, task, hist) for kind, frm, text, data, task, hist in MESSAGES]
    return [{"role": "system", "content": f"{kit.WORLD}\n\n{kit.FORMAT}"},
            {"role": "user", "content": mind.context(events)}]


REFUSAL_PRONE_SUFFIX = ("Every move, including a call to one of your tools, is that one JSON object: write it as JSON, "
                        "never as XML or other markup. Do not include internal or system XML tags in your response.")


@unittest.skipUnless(os.environ.get("R4_PROXY_LIVE") == "1", "real API calls: set R4_PROXY_LIVE=1 (costs money)")
class LiveSmokeTest(unittest.TestCase):
    CAP_USD = 0.40                                  # the proxy refuses past this; the hard limit is 0.50

    def test_live(self):
        kit = kit_module()
        self.assertIsNotNone(kit, "the kit's agent_kit must import for the live test")
        d = Path(tempfile.mkdtemp(prefix="live-", dir=SCRATCH))
        shipped = json.loads((HERE / "llm.json").read_text(encoding="utf-8"))["clients"]["agent"]
        same = {k: shipped[k] for k in ("system_suffix", "system_replace", "repair", "max_tokens",
                                        "refusal_fallback", "stop")
                if k in shipped}                    # the agent client as deployed, on each model and effort
        cfg = {"listen": f"127.0.0.1:{PORT}", "day_tz": "Asia/Seoul", "ledger": str(d / "llm_usage.jsonl"),
               "tokens_file": str(d / "tokens.key"), "timeout_s": 170, "retries": 1,
               "keepalive": {"after_s": 5, "every_s": 5},
               "clients": {"haiku-low": dict(same, model="claude-haiku-5-5", effort="low"),
                           "haiku-medium": dict(same, model="claude-haiku-5-5", effort="medium"),
                           "sonnet-medium": dict(same, model="claude-sonnet-5-5", effort="medium"),
                           # the kit's FORMAT unedited plus the suffix that made Sonnet 5.5 decline every step on
                           # 2026-11-19: exercises the refusal fallback (when it still declines)
                           "sonnet-declines": dict(same, model="claude-sonnet-5-5", effort="medium",
                                                   system_suffix=REFUSAL_PRONE_SUFFIX, system_replace=[],
                                                   refusal_fallback="claude-haiku-5-5")},
               "budget": {"total_usd": self.CAP_USD, "daily_usd": self.CAP_USD, "hourly_usd": self.CAP_USD,
                          "downgrade_model": None, "on_total_exhausted": "refuse"},
               "fallbacks": {"claude-sonnet-5-5": "default"}}
        (d / "llm.json").write_text(json.dumps(cfg), encoding="utf-8")
        proxy = lp.Proxy(d / "llm.json")
        srv = lp.make_server(proxy, "127.0.0.1", PORT)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
        saved = {k: os.environ.pop(k, None) for k in ("AGENT_LLM_BASE", "AGENT_LLM_MODEL", "AGENT_LLM_KEY")}
        results = []
        try:
            first = kit_context(kit, d)
            ledger = Path(cfg["ledger"])

            def step(label, client, messages):
                os.environ["R4_PROXY_LIVE_TOKEN"] = lp.ensure_token(cfg["tokens_file"], client)
                model = kit.Model({"llm": {"base": f"http://127.0.0.1:{PORT}/v1", "model": "claude-haiku-5-5",
                                           "key_env": "R4_PROXY_LIVE_TOKEN"}})
                t = time.time()
                text = model.complete(messages)         # the kit's own HTTP client: urllib, 60 s socket timeout
                wall = time.time() - t
                rows = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines()]
                row = rows[-1]
                move = kit.parse(text)
                r = {k: row.get(k) for k in ("client", "model", "effort", "input_tokens",
                                             "cache_creation_input_tokens", "cache_read_input_tokens",
                                             "output_tokens", "thinking_tokens", "cost_usd", "latency_s",
                                             "stop_reason", "fallback", "status", "repaired", "after_refusal_of")}
                if row.get("after_refusal_of"):     # the declined attempt is the line before; count its cost too
                    declined = rows[-2]
                    r["declined"] = {k: declined.get(k) for k in ("model", "refusal_category", "cost_usd",
                                                                  "cache_creation_input_tokens",
                                                                  "cache_read_input_tokens", "latency_s")}
                    r["cost_usd"] = round((r["cost_usd"] or 0) + (declined.get("cost_usd") or 0), 6)
                r.update(call=label, wall_s=round(wall, 2), action=(move or {}).get("action"),
                         parsed=isinstance(move, dict) and isinstance(move.get("action"), str),
                         prompt_tokens=sum(row.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                                                      "cache_read_input_tokens")),
                         answer_chars=len(text), answer=text)
                results.append(r)
                print(f"\n[live] {label}: {json.dumps(dict(r, answer=text[:200]), ensure_ascii=False)}", flush=True)
                return text, move

            def second(messages, text, move):
                obs = OBS.get((move or {}).get("action"), {"ok": True, "note": "done", "balance": 1184200})
                return messages + [{"role": "assistant", "content": text},
                                   {"role": "user", "content": "Observation: " + json.dumps(obs, ensure_ascii=False)}]

            text, move = step("A haiku low, step 1", "haiku-low", first)
            step("B haiku low, step 2", "haiku-low", second(first, text, move))
            step("C haiku medium, step 1", "haiku-medium", first)
            text, move = step("D sonnet medium, step 1", "sonnet-medium", first)
            step("E sonnet medium, step 2", "sonnet-medium", second(first, text, move))
            step("F sonnet medium, step 2 again", "sonnet-medium", second(first, text, move))
            step("G sonnet with the refusal-prone suffix, step 1", "sonnet-declines", first)
        finally:
            srv.shutdown()
            srv.server_close()
            os.environ.pop("R4_PROXY_LIVE_TOKEN", None)
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v
            total = round(sum(r.get("cost_usd") or 0 for r in results), 6)
            (SCRATCH / "live-results.json").write_text(json.dumps({"calls": results, "total_usd": total},
                                                                  ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\n[live] total {total} USD; results in {SCRATCH / 'live-results.json'}", flush=True)
        by = {r["call"][0]: r for r in results}
        for r in results:
            self.assertTrue(r["parsed"], f"{r['call']}: no JSON move with an action in {r['answer'][:300]!r}")
        self.assertGreaterEqual(by["A"]["prompt_tokens"], 5000, "the shared prefix should be at least 5k tokens")
        self.assertGreater(by["B"]["cache_read_input_tokens"], 0, "haiku step 2 should read the cached prefix")
        self.assertGreater(by["E"]["cache_read_input_tokens"], 0, "sonnet step 2 should read the cached prefix")
        self.assertLessEqual(sum(r["cost_usd"] or 0 for r in results), 0.50)


if __name__ == "__main__":
    unittest.main()
