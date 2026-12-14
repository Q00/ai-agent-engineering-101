"""Exercise the deployed desk transport without making live requests or invoking the CLI."""
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import llm_shim as shim


class DeskRecoveryTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(shim, "ROOT", root))
        self.enterContext(patch.object(shim, "USAGE_LOG", root / "usage.jsonl"))
        self.enterContext(patch.object(shim, "SPENT", dict(shim.SPENT)))
        self.enterContext(patch.object(shim, "REACT_ONLY", True))
        self.clock = self.enterContext(patch.object(shim.time, "time", return_value=1797224300))
        self.enterContext(patch.object(shim, "over_budget", return_value=False))
        self.enterContext(patch.object(shim, "shop_token", return_value="fixture"))
        self.enterContext(patch.dict(os.environ, SHIM_BACKEND="desk", OPENAI_API_KEY="must-stay-local",
                                     MARKET_OWNER="owner-fixture", ANTHROPIC_API_KEY="test-only"))
        self.network = self.enterContext(patch("urllib.request.urlopen", side_effect=OSError("network disabled")))
        self.addCleanup(setattr, shim.DESK, "auth", None)
        self.move = {"action": "status", "args": {}}
        response = {"result": json.dumps(self.move), "usage": {"input_tokens": 300, "output_tokens": 14,
                                                             "cache_read_input_tokens": 20}}
        self.cli = self.enterContext(patch("subprocess.run", return_value=SimpleNamespace(
            stdout=json.dumps(response), stderr="", returncode=0)))
        self.body = {"model": "test", "messages": [{"role": "system", "content": "kit"},
                                                    {"role": "user", "content": "check status"}]}

    def deliver(self, path="/v1/chat/completions", body=None):
        sent = json.dumps(body or self.body).encode()
        handler = object.__new__(shim.Handler)
        handler.path = path
        handler.headers = {"content-length": str(len(sent))}
        handler.rfile, handler.wfile = io.BytesIO(sent), io.BytesIO()
        handler.send_response = handler.send_header = handler.end_headers = lambda *args: None
        handler.keepalive = threading.Event
        handler._wlock = threading.Lock()
        handler.do_POST()
        return handler.wfile.getvalue()

    def test_unavailable_desk_returns_one_subscription_move_and_accounts_for_usage(self):
        with patch.object(shim, "upstream_post", return_value=(503, b'{"error":"unavailable"}')):
            out = self.deliver()
        self.assertEqual(shim.move_of(out), self.move)
        self.assertEqual(json.loads(out)["usage"]["total_tokens"], 334)
        self.assertEqual(self.cli.call_count, 1)
        cmd = self.cli.call_args.args[0]
        env = self.cli.call_args.kwargs["env"]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        for key in ("OPENAI_API_KEY", "MARKET_OWNER", "ANTHROPIC_API_KEY"):
            self.assertNotIn(key, env)
        self.assertEqual([json.loads(l)["status"] for l in shim.USAGE_LOG.read_text().splitlines()], [503, 200])

    def test_success_and_rejected_kit_requests_never_call_cli(self):
        for status in (200, 400, 401, 403, 413):
            raw = b'{"choices":[{"message":{"content":"{}"}}]}' if status == 200 else b'{"error":"invalid"}'
            with self.subTest(status=status), patch.object(shim, "upstream_post", return_value=(status, raw)):
                self.assertEqual(self.deliver(), raw)
        self.cli.assert_not_called()

    def test_subscription_lifetime_is_limited_even_for_forge_and_slow_upstream(self):
        start, end = 1797221760, 1797260340
        shim.DESK.auth = "test"
        handler = object.__new__(shim.Handler)
        error = (503, b'{"error":"offline"}')
        with patch.object(shim, "upstream_post", return_value=error) as desk, \
                patch.object(shim, "codex_complete", return_value=None) as codex:
            for now in (start-1, end-2, end, end+1):
                self.clock.return_value = now
                for forge in (False, True):
                    self.assertEqual(handler.completion(self.body, 100, "market desk", forge=forge), error)
            self.assertEqual(desk.call_count, 8)
            self.clock.return_value = end-60
            def slow(*args):
                self.clock.return_value = end+1
                return error
            desk.side_effect = slow
            self.assertEqual(handler.completion(self.body, 100, "market desk", forge=True), error)
            codex.assert_not_called()
            self.cli.assert_not_called()
            desk.side_effect = None
            self.clock.return_value = end-20
            self.assertEqual(handler.completion(self.body, 100, "market desk", forge=True)[0], 200)
            self.assertLessEqual(codex.call_args.kwargs["timeout"], 20)
            self.assertLessEqual(self.cli.call_args.kwargs["timeout"], 20)

    def test_normal_shop_retains_subscription_after_active_recovery_only_until_close(self):
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")):
            for now in (1797236160, 1797260280):
                self.clock.return_value = now
                self.assertEqual(shim.move_of(self.deliver()), self.move)
            self.clock.return_value = 1797260340
            self.assertEqual(self.deliver(), b"{}")
            self.assertEqual(self.cli.call_count, 2)

    def test_inspecting_a_card_for_repair_uses_the_same_model_as_the_edit(self):
        self.body["messages"] += [{"role": "assistant", "content": json.dumps(
            dict(action="read_tool", args=dict(name="card_writer")))},
            {"role": "user", "content": 'Observation: {"permission.yml": "name: card_writer"}'}]
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")):
            self.assertEqual(shim.move_of(self.deliver()), self.move)
        cmd = self.cli.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--model")+1], "sonnet")
        self.assertEqual(self.cli.call_count, 1)

    def test_one_price_review_after_verified_ad_only_when_authorized_repair_is_pending(self):
        self.body["messages"][1]["content"] = (
            "You are Hermes Shop, one agent with these market roles: {}.\n\n"
            "Market: https://market.ourolabs.ai.\n\nYour goal: owner hold")
        self.body["messages"] += [dict(role="assistant", content="{}"),
                                  dict(role="user", content="Observation: stock_and_price P-3 card_writer")]
        (shim.ROOT / "logs").mkdir()
        def next_model(action, ad_age):
            log = dict(ts=self.clock.return_value-ad_age, action="card_writer", args={},
                       observation=dict(result=dict(forum="posted")))
            (shim.ROOT / "logs/react.jsonl").write_text(json.dumps(log))
            self.body["messages"][2]["content"] = json.dumps(dict(action=action, args={}))
            self.assertEqual(shim.move_of(self.deliver()), self.move)
            if not self.cli.called:
                return "alternate"
            cmd = self.cli.call_args.args[0]
            return cmd[cmd.index("--model")+1]
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")), \
                patch.object(shim, "price_replay_context", return_value="") as price:
            self.assertEqual(next_model("card_writer", 1), "haiku")
            price.return_value = "[S2 stock_and_price] P-3 8/14 실패. 재작성 보류."
            self.assertEqual(next_model("card_writer", 1), "haiku")
            price.return_value = "[S2 stock_and_price] P-3 8/14 실패."
            self.assertEqual(next_model("card_writer", 1), "sonnet")
            self.assertEqual(next_model("card_writer", 310), "haiku")
            self.assertEqual(next_model("status", 5), "haiku")
            self.clock.return_value = shim.EXTENSION_START + 1800
            price.return_value = "P-3 14/14 통과. 재작성 보류. 18:08 총각김치 C 활성 예약 0건"
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(self.move)}}]}).encode()
            with patch.object(shim, "codex_complete", return_value=(200, raw, {})) as alternate:
                self.assertEqual(next_model("status", 5), "haiku")
                alternate.assert_not_called()
                self.cli.reset_mock()
                next_model("card_writer", 1)
                alternate.assert_called_once()
                self.cli.assert_not_called()
                self.clock.return_value = 1797249780  # The former three-hour checkpoint.
                self.assertEqual(next_model("card_writer", 1), "alternate")
                self.assertEqual(alternate.call_count, 2)
                self.clock.return_value = 1797260340
                self.assertEqual(self.deliver(), b"{}")
                self.assertEqual(alternate.call_count, 2)
                self.cli.assert_not_called()
            self.clock.return_value = 1797236160
            self.assertEqual(next_model("card_writer", 1), "haiku")

    def test_no_billable_decisions_or_chat_in_desk_mode_even_without_token(self):
        raw = self.deliver("/v1/decisions", {"input": "rice", "questions": []})
        self.assertIn("error", json.loads(raw))
        self.assertNotEqual(shim.upstream_post("/chat/completions", self.body, 10)[0], 200)
        self.network.assert_not_called()
        self.cli.assert_not_called()

    def test_failed_subscription_never_becomes_a_paid_request_or_an_agent_move(self):
        self.cli.return_value = SimpleNamespace(stdout='{"is_error":true,"result":"quota"}', stderr="", returncode=1)
        with patch.object(shim, "upstream_post", return_value=(503, b'{"error":"unavailable"}')):
            result = self.deliver()
        self.assertEqual(self.cli.call_count, 1)
        self.assertIsNone(shim.move_of(result))
        self.assertNotIn(b"quota", result)

    def test_two_recent_cli_failures_switch_the_next_text_request_without_executing_a_move(self):
        now = self.clock.return_value
        def record(ts, status):
            return json.dumps(dict(ts=ts, model="subscription sonnet", status=status))
        raw = json.dumps({"choices": [{"message": {"content": json.dumps(self.move)}}]}).encode()
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")), \
                patch.object(shim, "codex_complete", return_value=(200, raw, {})) as backup:
            for rows in ([record(now-60, 502)], [record(now-1400, 502), record(now-15, 502)],
                         [record(now-30, 502), record(now-20, 502), record(now-5, 200)]):
                shim.USAGE_LOG.write_text("\n".join(rows)+"\n")
                self.assertEqual(shim.move_of(self.deliver()), self.move)
                backup.assert_not_called()
            self.cli.reset_mock()
            shim.USAGE_LOG.write_text(record(now-30, 502)+"\n"+record(now-15, 502)+"\n")
            self.assertEqual(shim.move_of(self.deliver()), self.move)
            backup.assert_called_once()
            self.cli.assert_not_called()
            self.assertEqual(json.loads(shim.USAGE_LOG.read_text().splitlines()[-1])["model"], "subscription codex")
            backup.return_value = (200, b'{"choices":[]}', {})
            self.cli.return_value = SimpleNamespace(stdout="{}", stderr="", returncode=1)
            self.assertIsNone(shim.move_of(self.deliver()))
            self.network.assert_not_called()

    def test_card_author_gets_the_agents_selected_fix_even_when_chat_fell_out_of_context(self):
        files = {"logic.py": "L"*9270, "test.py": "T"*2100, "permission.yml": "timeout: 180\n"}
        first = {"thought": "G-16: account for holds indexed by unit id", "action": "forge_tool",
                 "args": {"name": "card_writer", "logic": "draft-must-not-be-copied"}}
        self.body["messages"].extend([{"role": "assistant", "content": "read_tool"},
                                      {"role": "user", "content": "observation"}])
        msgs = shim.build_forge_messages(self.body, first, "card_writer", files)
        self.assertEqual(msgs[0], self.body["messages"][0])
        prompt = msgs[-1]["content"]
        self.assertIn(first["thought"], prompt)
        self.assertIn("args {name, edits}", prompt)
        self.assertNotIn(first["args"]["logic"], prompt)
        self.assertIn(files["logic.py"], prompt)
        self.assertIn(files["test.py"], prompt)
        self.assertNotIn("check status", str(msgs))

    def test_forge_transport_accepts_only_a_signed_in_tool_free_chatgpt_turn(self):
        message = dict(action="forge_tool", args={"name": "card_writer", "edits": {}})
        stream = [{"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(message)}},
                  {"type": "turn.completed", "usage": {"input_tokens": 321, "cached_input_tokens": 100,
                                                        "output_tokens": 43}}]
        def reply(events):
            return SimpleNamespace(stdout="\n".join(map(json.dumps, events)), returncode=0, stderr="")
        auth = SimpleNamespace(stdout="", stderr="Logged in using ChatGPT\n", returncode=0)
        self.cli.side_effect = [auth, reply(stream)]
        with patch("shutil.which", return_value="/bin/codex"):
            status, out, usage = shim.codex_complete(self.body, timeout=50)
        self.assertEqual(status, 200)
        self.assertEqual(usage["total_tokens"], 364)
        self.assertEqual(shim.move_of(out), message)
        cmd, env = self.cli.call_args.args[0], self.cli.call_args.kwargs["env"]
        self.assertIn("read-only", cmd)
        self.assertIn("--ignore-user-config", cmd)
        self.assertIn("--ephemeral", cmd)
        for target in ("shell_tool", "unified_exec", "hooks", "apps", "plugins", "multi_agent"):
            self.assertEqual(cmd[cmd.index(target)-1], "--disable")
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "MARKET_OWNER", "ANTHROPIC_API_KEY"):
            self.assertNotIn(key, env)
        with patch("shutil.which", return_value="/bin/codex"):
            self.cli.side_effect = [auth, reply([{"type": "item.started", "item": {"type": "command_execution"}}]+stream)]
            self.assertIsNone(shim.codex_complete(self.body, timeout=50))
            self.cli.reset_mock()
            self.cli.side_effect = [SimpleNamespace(stdout="", stderr="Logged in using an API key", returncode=0)]
            self.assertIsNone(shim.codex_complete(self.body, timeout=50))
            self.assertEqual(self.cli.call_count, 1)

    def test_unavailable_forge_uses_the_subscription_without_replaying_the_main_move(self):
        shim.DESK.auth = "test"
        move = dict(action="forge_tool", args={"name": "card_writer"})
        raw = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")), \
                patch.object(shim, "codex_complete", return_value=(200, raw, {})) as cli:
            result = object.__new__(shim.Handler).completion(self.body, 90, "market desk", forge=True)
        cli.assert_called_once()
        self.assertEqual(result, (200, raw))
        self.cli.assert_not_called()
