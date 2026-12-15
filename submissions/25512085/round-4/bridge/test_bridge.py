"""Standard-library tests: stub Codex and bind only ephemeral loopback ports."""

import ast
import contextlib
import http.client
import io
import json
import os
import subprocess
import sys
import threading
import types
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import codex_keepalive as bridge
import run_agent


def shared_model():
    # Importing the whole kit requires market dependencies. Execute only its unchanged Model class.
    path = bridge.scripts_dir() / "agent_kit.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Model")
    kit = types.SimpleNamespace(os=os, KIT_VERSION="test")
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), vars(kit))
    return kit


class BridgeTests(unittest.TestCase):
    def enterContext(self, manager):
        """TestCase.enterContext compatibility for the deployed Python 3.10."""
        result = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        return result

    messages = [{"role": "system", "content": "private-prompt"},
                {"role": "user", "content": "next"}]
    path = "/v1/chat/completions"
    fake_action = '{"action":"sleep","args":{"seconds":30}}'

    def setUp(self):
        self.run_cli = self.enterContext(patch.object(bridge.subprocess, "run"))
        self.enterContext(patch.object(bridge.tempfile, "TemporaryDirectory",
                                       side_effect=lambda **_: contextlib.nullcontext("unused-mock-work")))
        # Fail closed rather than ever launching a real CLI if the fixture is not configured.
        self.run_cli.side_effect = RuntimeError("unexpected mocked CLI call")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.reader_request = types.SimpleNamespace(Request=urllib.request.Request, urlopen=opener.open)
        self.enterContext(patch.object(run_agent, "urllib",
                                       types.SimpleNamespace(request=self.reader_request, error=urllib.error)))
        with patch.object(sys, "path", [str(bridge.scripts_dir()), *sys.path]):
            import cli_model
        self.gate = threading.BoundedSemaphore(2)
        self.server = bridge.BridgeServer(("127.0.0.1", 0), cli_model.flatten, self.gate)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.client_model = run_agent.bridge_model(shared_model())
        self.base = f"http://127.0.0.1:{self.server.server_port}/v1"
        with patch.dict(os.environ, {"AGENT_LLM_BASE": self.base, "AGENT_LLM_MODEL": "terra",
                                     "AGENT_LLM_KEY": "private-key"}):
            self.model = self.client_model({})

    def connect(self):
        return http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)

    def post(self, body=None, path=None):
        if body is None:
            body = json.dumps({"messages": self.messages})
        with contextlib.closing(self.connect()) as conn:
            conn.request("POST", path or self.path, body, {"X-Request-ID": "private-request-id"})
            with conn.getresponse() as response:
                return response.status, response.getheader("X-Request-ID"), json.loads(response.read())

    def assert_error(self, result, status, code):
        actual, request_id, payload = result
        self.assertEqual(actual, status)
        self.assertRegex(request_id, r"^[0-9a-f]{32}$")
        self.assertEqual(payload, {"error": {"code": code, "message": bridge.ERROR_MESSAGES[code],
                                             "request_id": request_id}})

    def test_cli_errors_via_http_and_model_reader(self):
        cases = (
            ("timeout", subprocess.TimeoutExpired(["private-command"], 170, stderr="private-stderr"), TimeoutError),
            ("cli_not_found", FileNotFoundError("private-binary"), OSError),
            ("cli_failed", subprocess.CompletedProcess([], 1, self.fake_action, "private-stderr"), OSError),
            ("empty_response", subprocess.CompletedProcess([], 0, " \n", "private-stderr"), OSError),
            ("internal_error", RuntimeError("private-exception"), OSError),
        )
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            for code, outcome, kind in cases:
                with self.subTest(code=code):
                    self.run_cli.side_effect = outcome if isinstance(outcome, Exception) else None
                    self.run_cli.return_value = outcome
                    self.assert_error(self.post(), 200, code)
                    with self.assertRaisesRegex(kind, rf"{code}: .* \(request [0-9a-f]{{32}}\)$") as caught:
                        self.model.complete(self.messages)
                    self.assertNotIn("private-", str(caught.exception))
                    self.assertNotIn(self.fake_action, str(caught.exception))
        self.assertEqual(stdout.getvalue() + stderr.getvalue(), "")

    def test_success_preserves_last_message_and_invocation(self):
        self.run_cli.side_effect = None
        self.run_cli.return_value = subprocess.CompletedProcess([], 0, self.fake_action, "private-stderr")
        preferred = "\n" + self.fake_action + "\n"
        with patch.object(Path, "exists", return_value=True), patch.object(Path, "read_text", return_value=preferred):
            self.assertEqual(self.model.complete(self.messages), preferred)
        cmd, = self.run_cli.call_args.args
        args = self.run_cli.call_args.kwargs
        self.assertEqual(cmd[:9], ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
                                   "--color", "never", "-C"])
        self.assertEqual(cmd[-7:], ["-o", str(args["cwd"] / "last.txt"), "-m", "gpt-5.6-terra",
                                    "-c", "model_reasoning_effort=low", "-"])
        self.assertEqual(args["timeout"], 170)
        self.assertTrue(args["capture_output"] and args["text"])
        self.assertEqual(args["input"], "<instructions>\nprivate-prompt\n</instructions>\n\nnext"
                         "\n\nOutput ONLY the single JSON object for your next agent move (for example action: forge_tool, reply, write_note, sleep, or one of your forged tools). Do not use Codex local shell tools; emit the JSON response directly.")
        self.assertEqual(self.model.complete(self.messages), self.fake_action)

    def test_malformed_request_and_wrong_route(self):
        for body in ("{", "[]", "{}", '{"messages":[]}', '{"messages":[{"role":"user","content":42}]}'):
            with self.subTest(body=body):
                self.assert_error(self.post(body), 400, "invalid_request")
        self.assert_error(self.post(path="/not/completions"), 404, "not_found")
        with patch.object(bridge, "MAX_BODY", 1):
            self.assert_error(self.post(), 413, "request_too_large")
        self.run_cli.assert_not_called()

    def test_overload_is_429_without_launch(self):
        self.gate.acquire()
        self.gate.acquire()
        try:
            self.assert_error(self.post(), 429, "overload")
            with self.assertRaisesRegex(OSError, r"Model HTTP 429: overload: .* \(request [0-9a-f]{32}\)$"):
                self.model.complete(self.messages, timeout=3)
        finally:
            self.gate.release()
            self.gate.release()
        self.run_cli.assert_not_called()

    def test_heartbeat_then_structured_error(self):
        finish = threading.Event()

        def slow_cli(*args, **kwargs):
            finish.wait(3)
            return subprocess.CompletedProcess([], 7, self.fake_action, "private-stderr")

        self.run_cli.side_effect = slow_cli
        with patch.object(bridge, "HEARTBEAT", 0.01), contextlib.closing(self.connect()) as conn:
            conn.request("POST", self.path, json.dumps({"messages": self.messages}))
            try:
                with conn.getresponse() as response:
                    self.assertEqual(response.read(1), b" ")
                    finish.set()
                    self.assert_error((response.status, response.getheader("X-Request-ID"), json.loads(response.read())),
                                      200, "cli_failed")
            finally:
                finish.set()

    def test_preserves_token_refresh_request_and_socket_timeout(self):
        tokens = {"shop": "old", "buyer": ""}
        with patch.dict(os.environ, {"AGENT_LLM_BASE": "market"}):
            model = self.client_model({}, market="http://127.0.0.1:12345", ctx={"tokens": tokens})
        tokens["shop"] = "fresh"
        with patch.object(self.reader_request, "urlopen",
                          return_value=io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')) as urlopen:
            self.assertEqual(model.complete(self.messages, max_tokens=77), "ok")
            req, = urlopen.call_args.args
            self.assertEqual(urlopen.call_args.kwargs, {"timeout": 60})
            self.assertEqual(req.full_url, "http://127.0.0.1:12345/llm/v1/chat/completions")
            self.assertEqual(req.get_header("Authorization"), "Bearer fresh")
            self.assertEqual(req.get_header("User-agent"), "agent-market-kit/test")
            self.assertEqual(json.loads(req.data), {"messages": self.messages, "model": "market", "max_tokens": 77})

    def test_reader_ignores_untrusted_error_text_and_never_falls_through_to_choices(self):
        body = json.dumps({"error": {"code": "cli_failed", "message": "private-stderr", "request_id": "private-id"},
                           "choices": [{"message": {"content": self.fake_action}}]}).encode()
        for status in (None, 502):
            with self.subTest(status=status):
                options = {"return_value": io.BytesIO(body)} if status is None else {
                    "side_effect": urllib.error.HTTPError(self.base, status, "private-reason", {}, io.BytesIO(body))}
                with patch.object(self.reader_request, "urlopen", **options):
                    with self.assertRaisesRegex(OSError, r"cli_failed: The model CLI failed\.$") as caught:
                        self.model.complete(self.messages)
                    self.assertNotIn("private-", str(caught.exception))

    def test_reader_uses_total_deadline_and_sanitizes_non_json(self):
        finish = threading.Event()
        exited = threading.Event()

        def delayed(*args, **kwargs):
            try:
                finish.wait(3)
                return io.BytesIO(b"")
            finally:
                exited.set()

        with patch.object(self.reader_request, "urlopen", side_effect=delayed):
            try:
                with self.assertRaisesRegex(TimeoutError, "within 0.01 s"):
                    self.model.complete(self.messages, timeout=0.01)
            finally:
                finish.set()
                self.assertTrue(exited.wait(3))
        with patch.object(self.reader_request, "urlopen", return_value=io.BytesIO(b"private-body")):
            with self.assertRaisesRegex(OSError, r"Model response was not valid JSON\.$"):
                self.model.complete(self.messages)


if __name__ == "__main__":
    unittest.main()
