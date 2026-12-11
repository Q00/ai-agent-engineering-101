"""Loopback-only tests. Run with --original to exercise the pinned baseline."""
import ast
import asyncio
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
        if mode == "drip":
            self.send_response(200)
            self.end_headers()
            try:
                while not self.server.stop_drip.wait(0.025):
                    self.wfile.write(b" ")
                    self.server.drip_writes += 1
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
            old, new = [ast.parse(s.removeprefix("\ufeff")) for s in (source, fixed)]
            for tree in (old, new):
                model = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Model")
                model.body = [n for n in model.body if getattr(n, "name", None) != "complete"]
            if ast.dump(old) != ast.dump(new) or source.startswith("\ufeff") != fixed.startswith("\ufeff"):
                raise AssertionError("patch changed more than Model.complete")
            # Check the exact text outside the method in addition to the AST.
            def outside(text):
                tree = ast.parse(text.removeprefix("\ufeff"))
                model = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Model")
                method = next(n for n in model.body if getattr(n, "name", None) == "complete")
                lines = text.splitlines(keepends=True)
                return lines[:method.lineno - 1], lines[method.end_lineno:]
            if outside(source) != outside(fixed):
                raise AssertionError("patch changed text outside Model.complete")
            source = fixed
        cls.ns = model_namespace(CANDIDATE.read_text(encoding="utf-8") if CANDIDATE else source)

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        self.server.requests = []
        self.server.reply = (200, "application/json; charset=utf-8",
                             b'{"choices":[{"message":{"content":" answer "}}]}')
        self.server.stop_drip = threading.Event()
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
        self.model = self.ns["Model"].__new__(self.ns["Model"])
        self.model.key = "synthetic-key"
        self.model.model = "loopback-model"
        self.model.ctx = None
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.model.base = self.url + "/ok"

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

    def test_repeated_eof_preserves_errors_and_reaps_workers(self):
        start_threads = set(threading.enumerate())
        children = self.record_children()
        for mode, error in (("eof", http.client.RemoteDisconnected),
                            ("chunk_eof", http.client.IncompleteRead)):
            self.model.base = self.url + "/" + mode
            for _ in range(4):
                with self.assertRaises(error):
                    self.model.complete([], timeout=2)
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
