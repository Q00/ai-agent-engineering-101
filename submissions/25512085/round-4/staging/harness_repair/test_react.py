"""Offline v90 regression tests; --baseline uses the unmodified production blob."""
import asyncio
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "kit"
REPO = HERE.parents[4]
PIN = "e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db"
BASE = "df87e54500b6ec4529d67171e263562eeb8f42f1"
BASELINE = "--baseline" in sys.argv
if BASELINE:
    sys.argv.remove("--baseline")
CANDIDATE = None
if "--candidate" in sys.argv:
    i = sys.argv.index("--candidate")
    CANDIDATE = Path(sys.argv.pop(i + 1)).resolve(strict=True)
    sys.argv.pop(i)


def source():
    name = (KIT / "agent_kit.py").relative_to(REPO).as_posix()
    data = subprocess.check_output(["git", "cat-file", "blob", f"{BASE}:{name}"], cwd=REPO)
    assert hashlib.sha256(data).hexdigest() == PIN
    return data.decode("utf-8")


def load():
    text = source()
    if CANDIDATE:
        text = CANDIDATE.read_text(encoding="utf-8")
    elif not BASELINE:
        from react_fix import apply
        text = apply(text)
    sys.path.insert(0, str(KIT))
    k = ModuleType("test_harness_candidate")
    k.__file__ = str(CANDIDATE or KIT / "agent_kit.py")
    with patch.dict(sys.modules, {"maroo": ModuleType("maroo"), "market_kit": ModuleType("market_kit")}):
        exec(compile(text, "<v90-candidate>", "exec"), k.__dict__)
    return k


class Harness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.k = load()

    def setUp(self):
        self.s = self.enterContext(ExitStack())
        self.root = Path(self.s.enter_context(tempfile.TemporaryDirectory()))
        k = self.k
        self.log = self.s.enter_context(patch.object(k, "log"))
        self.ctx = dict(name="fixture", addresses={"shop": "fixture"}, tokens={}, market="fixture")
        tb = k.Toolbox.__new__(k.Toolbox)
        tb.ctx, tb.lock, tb.stats = self.ctx, threading.RLock(), {"shop_inventory": {"uses": 17, "fails": 2}}
        self.names = ["recent_shop_settlements", "supply_stock", "inventory_units", "sales_handler",
                      "shop_inventory", "reservation_ledger_check", "read_checkout_rules"]
        tb.tools = {n: dict(description="demo", version=7) for n in self.names}
        self.m = k.Mind(self.root, {"max_steps": 2}, Mock(), tb, self.ctx, ["shop"])
        self.m.approved_forge = Mock()
        self.m.approved_forge.prompt.return_value = ""
        self.m.liveness = Mock()
        self.m.step_log = Mock()
        self.s.enter_context(patch.object(k.shop_restock_context, "sample", return_value={}))
        self.s.enter_context(patch.object(k.shop_restock_context, "inject", side_effect=lambda s, _: s))
        self.ev = k.Event("a2a", "fixture", "정산 확인 및 재고 가격 조회")

    def test_versioned_listing_routes_only_executable_tools(self):
        ordinary = self.m.context([])
        ctx = self.m.context([self.ev])
        rows = re.findall(r"^- (\w+) \(v7,", ctx, re.M)
        self.assertEqual(rows[:1], ["shop_inventory"])
        self.assertEqual(set(rows), set(self.names) & self.k.A2A_ACTIONS)
        self.assertEqual(len(rows), 5)
        self.assertIn("used 17, failed 2", ctx)
        self.assertEqual(len(re.findall(r"^- (\w+) \(v7,", ordinary, re.M)), 7)

    def test_context_failure_visible_without_exception_message(self):
        import harness_bdi, harness_tool_router
        with patch.object(harness_bdi, "extract_bdi", side_effect=KeyError("test-private")), \
             patch.object(harness_tool_router, "analyze_transitions", side_effect=OSError("test-private")):
            ctx = self.m.context([self.ev])
        logs = str(self.log.call_args_list)
        for label in ("harness_bdi", "KeyError", "harness_tool_router", "OSError"):
            self.assertIn(label, logs)
        self.assertNotIn("test-private", logs)
        self.assertIn("shop_inventory", ctx)
        self.assertNotIn("recent_shop_settlements", ctx)

    def test_waiting_model_and_policy_observation_newlines(self):
        self.m.deliver(self.ev)
        prompts = []
        def complete(messages):
            prompts.append([m.copy() for m in messages])
            return json.dumps(dict(action="shop_inventory", args={}) if len(prompts) == 1 else
                              dict(action="reply", args={"to": self.ev.id, "text": "fixture"}))
        self.m.model.complete.side_effect = complete
        self.m._sales_call = Mock(return_value="stock fixture")
        with patch.object(self.k.shop_restock_context, "observation", side_effect=lambda n,o,r: (o,"policy fixture")):
            self.m.run_once([self.ev])
        self.assertTrue(self.ev.done.is_set())
        self.assertIn("\nA2A customers", prompts[0][0]["content"])
        self.assertIn("Observation: policy fixture\nstock fixture", [m["content"] for m in prompts[1]])

    def test_sleep_values(self):
        for val, expected in ((60.0,60), ("60.9",60), (15,30), (9000,3600), ("NaN",300),
                              ("inf",300), (True,300), (None,300), ("bad",300)):
            with self.subTest(value=val):
                self.m.model.complete.return_value = json.dumps({"action":"sleep","args":{"seconds":val}})
                self.m.run_once([])
                self.assertEqual(self.m.step_log.call_args.kwargs["sleep_seconds"], expected)

    def test_actual_transport_gets_remaining_customer_budget(self):
        self.m.model = self.k.Model.__new__(self.k.Model)
        self.ev.reply_by = time.monotonic() + 4
        self.m.deliver(self.ev)
        def complete(messages, *, timeout):
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 4)
            return json.dumps(dict(action="reply",args={"to":self.ev.id,"text":"fixture"}))
        self.m.model.complete = Mock(side_effect=complete)
        self.m.agent["max_steps"] = 1
        self.m.run_once([self.ev])
        self.assertTrue(self.ev.done.is_set())
        self.m.model.complete.assert_called_once()

    def test_customer_budget_expiry_is_not_a_provider_outage(self):
        clock = Mock(wraps=time)
        clock.monotonic.return_value = 100
        self.ev.reply_by = 120
        self.m.model = self.k.Model.__new__(self.k.Model)
        def expire(messages, *, timeout):
            self.assertEqual(timeout, 20)
            clock.monotonic.return_value = 121
            raise TimeoutError
        self.m.model.complete = Mock(side_effect=expire)
        self.m.agent["max_steps"] = 1
        with patch.object(self.k, "time", clock):
            self.m.deliver(self.ev)
            self.m.run_once([self.ev])
        self.m.model.complete.assert_called_once()
        self.assertEqual(self.m.model_failures, 0)
        clock.sleep.assert_not_called()

    def test_history_same_task_http(self):
        async def turns():
            m = self.m
            seen = []
            def deliver(e):
                seen.append(list(e.history))
                m.pending[e.id] = e
                self.assertEqual(m.reply({"to":e.id,"text":"OK"}), "sent")
            m.deliver = deliver
            app = self.k.agent_app(self.root, "fixture", m, m.toolbox, [None])
            task = None
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as c:
                for i in range(23):
                    msg = dict(messageId=str(i),role="ROLE_USER",parts=[{"text":str(i)}])
                    if task:
                        msg["taskId"] = task
                    resp = await c.post("/", headers={"A2A-Version":"1.0"}, json=dict(
                        jsonrpc="2.0",id=i,method="SendMessage",params={"message":msg}))
                    resp.raise_for_status()
                    tid = resp.json()["result"]["task"]["id"]
                    self.assertIn(task, (None,tid))
                    task = tid
            self.assertEqual(max(map(len,seen)), 40)
            self.assertEqual(seen[-1][0], {"them":"2"})
        with patch.object(self.k,"_auto_sales_handler",return_value=None), patch.object(self.k,"talk_seen"):
            asyncio.run(turns())

    def test_asgi_customer_turn_enforces_allowlist_independent_of_ranking(self):
        k, m = self.k, self.m
        m.agent["max_steps"] = 3
        proposals = iter(("recent_shop_settlements","shop_inventory","reply"))
        def model(messages):
            action = next(proposals)
            if action == "shop_inventory":
                self.assertIn("Operations are paused", messages[-1]["content"])
            if action == "reply":
                self.assertIn("fixture price 3000", messages[-1]["content"])
            return json.dumps({"action":action, "args":{"to":m.waiting_customers()[0].id,
                                                       "text":"모의 재고 1개, 가격 3000"}})
        m.model.complete.side_effect = model
        m.toolbox.call = Mock(return_value="fixture price 3000")
        deliver = m.deliver
        def wake(event):
            deliver(event)
            m.run_once([event])
        m.deliver = wake
        async def send():
            app = k.agent_app(self.root, "fixture", m, m.toolbox, [None])
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as c:
                resp = await c.post("/", headers={"A2A-Version":"1.0"}, json=dict(
                    jsonrpc="2.0",id=1,method="SendMessage",params={"message":{
                        "messageId":"m1","role":"ROLE_USER","parts":[{"text":"이전 정산과 새 상품 재고 가격을 확인해 주세요"}]}}))
                resp.raise_for_status()
                task = resp.json()["result"]["task"]
                self.assertEqual(task["status"]["message"]["parts"][0]["text"], "모의 재고 1개, 가격 3000")
                self.assertFalse(task.get("artifacts"))
        with patch.object(k,"_auto_sales_handler",return_value=None), patch.object(k,"talk_seen"), \
             patch.object(k.shop_restock_context,"observation",side_effect=lambda n,o,r: (o,"")):
            asyncio.run(send())
        self.assertEqual([c.args[0] for c in m.toolbox.call.call_args_list], ["shop_inventory"])

    def test_stop_signal_after_directory_failure(self):
        k = self.k
        (self.root/"agent.json").write_text("{}")
        market, mk, tb = Mock(), Mock(), Mock()
        market.c.get.side_effect = OSError
        mk.Market.return_value = market
        with patch.object(k, "mk", mk), patch.object(k, "Signer"), patch.object(k, "Mind"), \
             patch.object(k, "Toolbox", return_value=tb), patch.object(k, "Model") as model, patch.object(k, "maroo", Mock()):
            with self.assertRaises(SystemExit):
                k.cmd_run(SimpleNamespace(dir=self.root,buyer_only=True,market="fixture",name="fixture",owner=None))
        tb.stop_rescan.set.assert_called_once_with()
        model.return_value.close.assert_called_once_with()

    def test_stop_signal_on_interrupt_and_promo_worker(self):
        k = self.k
        (self.root/"agent.json").write_text("{}")
        mk, tb, bridge, clock = Mock(), Mock(), Mock(), Mock()
        tb.stop_rescan = threading.Event()
        mk.Market.return_value.join.return_value = {"name":"fixture","round":4}
        mk.Market.return_value.token = {"buyer":"fixture"}
        clock.sleep.side_effect = KeyboardInterrupt
        self.s.enter_context(patch.dict(sys.modules, {"promo_shop_bridge":bridge}))
        with patch.object(k, "mk", mk), patch.object(k, "Signer"), patch.object(k, "Mind"), \
             patch.object(k, "Toolbox", return_value=tb), patch.object(k, "Model") as model, patch.object(k, "maroo", Mock()), \
             patch.object(k, "serve"), patch.object(k, "agent_app"), patch.object(k, "threading", Mock()) as th, \
             patch.object(k, "time", clock):
            k.cmd_run(SimpleNamespace(dir=self.root,buyer_only=True,market="fixture",name="fixture",owner=None,
                                      port=1111,tunnel=False,public_url=None,app=False))
            self.assertTrue(tb.stop_rescan.is_set())
            model.return_value.close.assert_called_once_with()
            worker, = [c.kwargs["target"] for c in th.Thread.call_args_list if c.kwargs.get("name") == "promo-forum"]
            worker()  # Already stopped: must not call the publisher.
            bridge.tick.assert_not_called()
            tb.stop_rescan.clear()
            def tick(*_):
                tb.stop_rescan.set()
                return {"state":"idle"}
            bridge.tick.side_effect = tick
            worker()
            bridge.tick.assert_called_once()
            clock.sleep.assert_called_once_with(60)  # Only cmd_run's main loop slept.


if __name__ == "__main__":
    unittest.main()
