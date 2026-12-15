"""Loopback-only tests. Run with --original to exercise the pinned baseline."""
import ast
import asyncio
import base64
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
import urllib.error
import urllib.request


PIN = "df87e545:submissions/25512085/round-4/kit/agent_kit.py"
ORIGINAL = "--original" in sys.argv
if ORIGINAL:
    sys.argv.remove("--original")
CANDIDATE = None
if "--candidate" in sys.argv:
    i = sys.argv.index("--candidate")
    CANDIDATE = Path(sys.argv.pop(i + 1))
    sys.argv.pop(i)


def model_namespace(source):
    # Compile the two classes without importing or starting the operational kit.
    tree = ast.parse(source.removeprefix("\ufeff"))
    names = {"Model", "ModelResponseError"}
    tree.body = [node for node in tree.body
                 if isinstance(node, ast.ClassDef) and node.name in names]
    namespace = dict(globals(), KIT_VERSION="synthetic-kit")
    exec(compile(tree, PIN, "exec"), namespace)
    return namespace


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((self.path, self.headers, body))
        mode = self.path.split("/")[1]
        if mode == "eof":
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        if mode == "chunk_eof":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"8\r\nabc")
            return
        if mode == "long_header":
            self.wfile.write(b"HTTP/1.0 200 OK\r\nX-Long: " + b"x" * 70_000 + b"\r\n\r\n")
            return
        if mode == "bad_status":
            self.wfile.write(b"synthetic-private-invalid-status\r\n")
            return
        if mode == "drip":
            self.send_response(200)
            self.end_headers()
            try:
                while not self.server.stop_drip.wait(0.025):
                    self.wfile.write(b" ")
                    self.server.drip_writes += 1
                    self.server.drip_started.set()
            except OSError:
                self.server.peer_closed = True
            finally:
                self.server.drip_done.set()
            return
        status, kind, response = self.server.reply
        self.send_response(status)
        if kind is not None:
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = subprocess.check_output(["git", "show", PIN],
                                         cwd=Path(__file__).resolve().parent).decode("utf-8")
        if not ORIGINAL:
            from model_fix import apply
            fixed = apply(source)
            # Strip only the permitted lines, then compare all remaining text.
            def outside(text, patched):
                tree = ast.parse(text.removeprefix("\ufeff"))
                model = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Model")
                methods = {n.name: n for n in model.body if isinstance(n, ast.FunctionDef)}
                method = methods["complete"]
                lines = text.splitlines(keepends=True)
                end = method.end_lineno
                if patched:
                    close = methods["close"]
                    if close.lineno != end + 2 or lines[end].strip():
                        raise AssertionError("close must immediately follow complete")
                    end = close.end_lineno
                del lines[method.lineno - 1:end]
                if patched:
                    init = methods["__init__"].lineno
                    expected = [
                        "self._completion_lock = threading.Lock()",
                        "self._completion_children = {}",
                        "self._completion_closed = False",
                    ]
                    if [line.strip() for line in lines[init:init + 3]] != expected:
                        raise AssertionError("unexpected Model initialization changes")
                    del lines[init:init + 3]
                return lines
            if outside(source, False) != outside(fixed, True):
                raise AssertionError("patch changed text outside Model transport/shutdown")
            source = fixed
        cls.ns = model_namespace(CANDIDATE.read_text(encoding="utf-8") if CANDIDATE else source)

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        self.server.requests = []
        self.server.reply = (200, "application/json; charset=utf-8",
                             b'{"choices":[{"message":{"content":" answer "}}]}')
        self.server.stop_drip = threading.Event()
        self.server.drip_started = threading.Event()
        self.server.drip_done = threading.Event()
        self.server.peer_closed = False
        self.server.drip_writes = 0
        self.server_thread = threading.Thread(target=self.server.serve_forever,
                                              kwargs={"poll_interval": 0.02})
        self.server_thread.start()
        self.addCleanup(self.close_fixture)
        proxy = patch.dict(os.environ, {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})
        proxy.start()
        self.addCleanup(proxy.stop)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        with patch.dict(os.environ, {"AGENT_LLM_BASE": self.url + "/ok",
                                     "AGENT_LLM_MODEL": "loopback-model", "AGENT_LLM_KEY": "synthetic-key"}):
            self.model = self.ns["Model"]({})
        if not ORIGINAL:
            self.addCleanup(self.model.close)

    def close_fixture(self):
        self.server.stop_drip.set()
        self.server.shutdown()
        self.server_thread.join()
        self.server.server_close()

    def record_children(self):
        children = []
        real_popen = subprocess.Popen

        def record(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            children.append(child)
            return child

        recorder = patch.object(subprocess, "Popen", side_effect=record)
        recorder.start()
        self.addCleanup(recorder.stop)
        return children

    def test_slow_drip_closes_peer_after_total_deadline(self):
        self.model.base = self.url + "/drip"
        # Includes Windows interpreter startup. Require multiple writes AND
        # observed peer closure; timing out before connecting is not a pass.
        timeout = 2.0
        children = self.record_children()
        for _ in range(3):
            self.server.drip_done.clear()
            self.server.peer_closed = False
            self.server.drip_writes = 0
            started = time.monotonic()
            with self.assertRaisesRegex(TimeoutError, r"the model did not answer within 2\.0 s"):
                self.model.complete([], timeout=timeout)
            elapsed = time.monotonic() - started
            self.assertGreaterEqual(elapsed, timeout - 0.03)
            self.assertLess(elapsed, timeout + 0.65)
            stopped = self.server.drip_done.wait(0.75)
            print(f"drip: elapsed={elapsed:.3f}s writes={self.server.drip_writes} peer_closed={stopped and self.server.peer_closed}")
            self.assertGreaterEqual(self.server.drip_writes, 2)
            self.assertTrue(stopped and self.server.peer_closed,
                            "caller timed out but the HTTP peer kept sending")
        self.assertEqual(3, len(self.server.requests))
        if not ORIGINAL:
            self.assertEqual(3, len(children))
            self.assertTrue(all(c.returncode not in (None, 0) for c in children))
            self.assertTrue(all(c.stdin.closed and c.stdout.closed for c in children))

    @unittest.skipIf(ORIGINAL, "baseline has no subprocess pipes")
    def test_deadline_reaps_child_even_if_it_never_reads_stdin(self):
        real_popen = subprocess.Popen
        children = []

        def stall(args, **kwargs):
            child = real_popen([*args[:-1], "import time; time.sleep(10)"], **kwargs)
            children.append(child)
            return child

        started = time.monotonic()
        with patch.object(subprocess, "Popen", side_effect=stall):
            with self.assertRaisesRegex(TimeoutError, r"the model did not answer within 0\.55 s"):
                self.model.complete([{"content": "x" * 2_000_000}], timeout=0.55)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.2)
        self.assertEqual(1, len(children))
        self.assertNotIn(children[0].returncode, (None, 0))
        self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)
        self.assertFalse(any(t.name == "model-complete-pipe" for t in threading.enumerate()))
        self.assertEqual([], self.server.requests)
        print(f"blocked stdin: elapsed={elapsed:.3f}s child reaped, pipes closed")

    @unittest.skipIf(ORIGINAL, "baseline has no model shutdown")
    def test_close_reaps_active_daemon_request_before_returning(self):
        children = self.record_children()
        self.model.base = self.url + "/drip"
        errors = []

        def complete():
            try:
                self.model.complete([], timeout=15)
            except Exception as error:
                errors.append(error)

        caller = threading.Thread(target=complete, daemon=True)
        caller.start()
        self.assertTrue(self.server.drip_started.wait(5), "HTTP peer never began writing")
        self.assertTrue(caller.is_alive())
        started = time.monotonic()
        self.model.close()
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 2)
        self.assertEqual(1, len(children))
        self.assertNotIn(children[0].returncode, (None, 0))
        self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)
        self.assertFalse(any(t.name == "model-complete-pipe" for t in threading.enumerate()))
        self.assertTrue(self.server.drip_done.wait(0.75) and self.server.peer_closed)
        caller.join(2)
        self.assertFalse(caller.is_alive())
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], self.ns["ModelResponseError"])
        self.assertEqual("model is closed", str(errors[0]))
        self.model.close()
        with self.assertRaisesRegex(self.ns["ModelResponseError"], "model is closed"):
            self.model.complete([], timeout=2)
        self.assertEqual(1, len(children))
        self.assertEqual(1, len(self.server.requests))
        print(f"close: elapsed={elapsed:.3f}s child reaped, pipes/pump closed, peer_closed=True")

    @unittest.skipIf(ORIGINAL, "baseline has no model shutdown")
    def test_close_prevents_spawn_while_a_call_is_preparing(self):
        children = self.record_children()
        preparing, resume = threading.Event(), threading.Event()
        errors = []
        dumps = json.dumps

        def gate(value, *args, **kwargs):
            if isinstance(value, dict) and value.get("model") == "loopback-model":
                preparing.set()
                if not resume.wait(5):
                    raise AssertionError("call was not released")
            return dumps(value, *args, **kwargs)

        def complete():
            try:
                self.model.complete([], timeout=3)
            except Exception as error:
                errors.append(error)

        caller = threading.Thread(target=complete, daemon=True)
        with patch.object(json, "dumps", side_effect=gate):
            caller.start()
            try:
                self.assertTrue(preparing.wait(2))
                self.model.close()
            finally:
                resume.set()
                caller.join(2)
        self.assertFalse(caller.is_alive())
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], self.ns["ModelResponseError"])
        self.assertEqual("model is closed", str(errors[0]))
        self.assertEqual([], children)
        self.assertEqual([], self.server.requests)

    @unittest.skipIf(ORIGINAL, "baseline has no model shutdown")
    def test_close_can_finish_an_interrupted_cleanup(self):
        real_popen = subprocess.Popen
        children = []
        caller = threading.current_thread()
        interrupted = False

        def stall(args, **kwargs):
            child = real_popen([*args[:-1], "import time; time.sleep(10)"], **kwargs)
            real_wait = child.wait

            def wait(*args, **kwargs):
                nonlocal interrupted
                if threading.current_thread() is caller and not interrupted:
                    interrupted = True
                    raise KeyboardInterrupt
                return real_wait(*args, **kwargs)

            child.wait = wait
            children.append(child)
            return child

        with patch.object(subprocess, "Popen", side_effect=stall):
            with self.assertRaises(KeyboardInterrupt):
                self.model.complete([], timeout=0.55)
        self.model.close()
        self.assertTrue(interrupted)
        self.assertEqual(1, len(children))
        self.assertNotIn(children[0].returncode, (None, 0))
        self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)
        self.assertFalse(any(t.name == "model-complete-pipe" for t in threading.enumerate()))

    def test_repeated_eof_preserves_errors_and_reaps_workers(self):
        start_threads = set(threading.enumerate())
        children = self.record_children()
        for mode, error in (("eof", http.client.RemoteDisconnected),
                            ("chunk_eof", http.client.IncompleteRead)):
            self.model.base = self.url + "/" + mode
            for _ in range(4):
                with self.assertRaises(error) as raised:
                    self.model.complete([], timeout=2)
                if mode == "chunk_eof":
                    self.assertEqual(b"", raised.exception.partial)
                    self.assertIsNone(raised.exception.expected)
                else:
                    self.assertEqual("Remote end closed connection without response", str(raised.exception))
        self.model.base = self.url + "/ok"
        self.assertEqual(" answer ", self.model.complete([], timeout=2))
        self.assertEqual(9, len(self.server.requests))
        leaked_threads = [t.name for t in threading.enumerate() if t not in start_threads
                          and "process_request_thread" not in t.name]
        self.assertEqual([], leaked_threads)
        if not ORIGINAL:
            self.assertEqual(9, len(children))
            self.assertEqual([0] * 9, [c.returncode for c in children])
            self.assertTrue(all(c.stdin.closed and c.stdout.closed for c in children))
        print(f"eof: 8 errors, 1 recovery, {len(children)} reaped workers, {len(leaked_threads)} leftover threads")

    def test_line_too_long_message_is_not_rewrapped(self):
        self.model.base = self.url + "/long_header"
        with self.assertRaises(http.client.LineTooLong) as raised:
            self.model.complete([], timeout=3)
        self.assertEqual(str(http.client.LineTooLong("header line")), str(raised.exception))

    @unittest.skipIf(ORIGINAL, "baseline forwards opaque provider text")
    def test_unknown_transport_error_is_sanitized(self):
        self.model.base = self.url + "/bad_status"
        with self.assertRaises(OSError) as raised:
            self.model.complete([], timeout=3)
        self.assertEqual("model request failed", str(raised.exception))

    def test_connection_refused_preserves_urlerror_reason(self):
        # Keeping this socket bound but not listening reserves a refused port.
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            self.model.base = f"http://127.0.0.1:{reserved.getsockname()[1]}"
            with self.assertRaises(urllib.error.URLError) as direct:
                urllib.request.urlopen(self.model.base, timeout=60)
            with self.assertRaises(urllib.error.URLError) as raised:
                self.model.complete([], timeout=10)
        reason, expected = raised.exception.reason, direct.exception.reason
        self.assertIsInstance(reason, ConnectionRefusedError)
        self.assertEqual(expected.errno, reason.errno)
        self.assertEqual(expected.strerror, reason.strerror)
        self.assertEqual(expected.args, reason.args)
        self.assertEqual(str(direct.exception), str(raised.exception))
        if os.name == "nt":
            self.assertEqual(10061, reason.winerror)
        print(f"connection refused: errno={reason.errno}, winerror={getattr(reason, 'winerror', None)}")

    def test_running_event_loop_headers_body_and_token_rotation(self):
        messages = [{"role": "user", "content": "합성"}]

        async def call():
            self.assertEqual(" answer ", self.model.complete(messages, max_tokens=73))
            self.model.ctx = {"tokens": {"empty": "", "active": "local-token"}}
            self.assertEqual(" answer ", self.model.complete(messages, max_tokens=19, timeout=2))

        asyncio.run(call())
        for (path, headers, body), key, tokens in zip(
                self.server.requests, ("synthetic-key", "local-token"), (73, 19), strict=True):
            self.assertEqual("/ok/chat/completions", path)
            self.assertEqual("Bearer " + key, headers["Authorization"])
            self.assertEqual("application/json", headers["Content-Type"])
            self.assertEqual("agent-market-kit/synthetic-kit", headers["User-Agent"])
            self.assertEqual({"model": "loopback-model", "messages": messages, "max_tokens": tokens},
                             json.loads(body))

    def test_response_errors_redact_body_and_preserve_status(self):
        for status, kind, body, expected in (
                (503, "text/html", b"synthetic-private", "HTTP 503"),
                (200, "text/html; charset=utf-8", b"<p>local</p>",
                 "invalid response (HTTP 200; text/html; 12 bytes)"),
                (202, "application/octet-stream", b"\xff",
                 "invalid response (HTTP 202; other; 1 bytes)"),
                (200, None, b"\xff", "invalid response (HTTP 200; text/plain; 1 bytes)"),
                (200, "application/json", b'{"error":{"code":"overload"}}',
                 "backend error (overload)"),
                (200, "application/json", b'{"error":{"code":"synthetic-private"}}',
                 "backend error (other)"),
                (200, "application/json", b'{"choices":[{"message":{"content":" "}}]}',
                 "response contains no completion"),
                (200, "application/json", b" " * (8 * 1024 * 1024 + 1),
                 "invalid response (HTTP 200; application/json; 8388609 bytes)")):
            with self.subTest(expected=expected):
                self.server.reply = status, kind, body
                with self.assertRaises(self.ns["ModelResponseError"]) as raised:
                    self.model.complete([], timeout=2)
                self.assertEqual(expected, str(raised.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
