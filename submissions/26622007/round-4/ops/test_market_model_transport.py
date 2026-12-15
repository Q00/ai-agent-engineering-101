"""Offline contract tests at Model.complete / urllib transport."""
import concurrent.futures
import io
import json
from email.utils import formatdate
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path[:0] = [str(Path(__file__).resolve().parent),
                str(Path(__file__).resolve().parents[4] / 'scripts' / 'round4')]
import agent_kit as kit
import agent_kit_records as records

MESSAGES = [{'role': 'user', 'content': 'offline'}]
BASE = 'https://market.invalid'


def model(market=True):
    with patch.dict('os.environ', {}, clear=True):
        return kit.Model({'llm': {'base': 'market' if market else 'https://luna.invalid/v1',
                                  'model': 'luna'}}, BASE, {'tokens': {'shop': 'offline'}})


def ok():
    return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')


class TransportTest(unittest.TestCase):
    def test_slow_headers_release_slots_at_initial_and_retry_deadlines(self):
        for retry in (False, True):
            with self.subTest(retry=retry):
                stop, disconnected = threading.Event(), threading.Event()
                lock = threading.Lock()
                attempts = {}

                class Handler(BaseHTTPRequestHandler):
                    def log_message(self, *args):
                        pass

                    def do_POST(self):
                        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                        message = data['messages'][0]['content']
                        if message == 'fast':
                            self.send_response(200)
                            self.send_header('Content-Length', str(len(ok().getvalue())))
                            self.end_headers()
                            self.wfile.write(ok().getvalue())
                            return
                        with lock:
                            attempts[message] = attempts.get(message, 0) + 1
                            first = attempts[message] == 1
                        if retry and first:
                            self.send_response(429)
                            self.send_header('Content-Length', '0')
                            self.end_headers()
                            return
                        try:
                            self.wfile.write(b'HTTP/1.1 200 OK\r\nX-Slow: ')
                            while not stop.wait(.02):
                                self.wfile.write(b'x')
                        except (BrokenPipeError, ConnectionResetError):
                            disconnected.set()

                with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()

                    def complete(message, timeout):
                        m = model()
                        m.base = f'http://127.0.0.1:{server.server_port}'
                        return m.complete([{'role': 'user', 'content': message}], timeout=timeout)

                    try:
                        with patch('market_model_transport._RETRY_BUDGET', .55), \
                             patch('market_model_transport.random.uniform', return_value=.01), \
                             concurrent.futures.ThreadPoolExecutor(2) as pool:
                            start = time.monotonic()
                            initial = [pool.submit(complete, f'slow-{i}', 2.5 if retry else .55)
                                       for i in range(2)]
                            for f in initial:
                                with self.assertRaises(TimeoutError):
                                    try:
                                        f.result(1.4)
                                    except concurrent.futures.TimeoutError:
                                        # Future.result and the application use the same
                                        # exception type; a still-running future is a failure.
                                        self.assertTrue(f.done(), 'caller remained blocked after deadline')
                                        raise
                            self.assertLess(time.monotonic() - start, 1.4)
                            self.assertTrue(disconnected.wait(.4), 'slow header socket stayed open')
                            self.assertEqual(complete('fast', .5), 'ok')
                    finally:
                        stop.set()
                        server.shutdown()
                        thread.join(2)

    def test_slow_response_bodies_release_both_wire_slots(self):
        both = threading.Event()
        stop = threading.Event()
        lock = threading.Lock()
        slow = 0

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                nonlocal slow
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                fast = data['messages'][0]['content'] == 'fast'
                self.send_response(200)
                self.send_header('Content-Length', str(len(ok().getvalue()) if fast else 10000))
                self.end_headers()
                try:
                    if fast:
                        self.wfile.write(ok().getvalue())
                    else:
                        with lock:
                            slow += 1
                            if slow == 2:
                                both.set()
                        while not stop.wait(.025):
                            self.wfile.write(b' ')
                except (BrokenPipeError, ConnectionResetError):
                    pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            def complete(message, timeout):
                m = model()
                m.base = f'http://127.0.0.1:{server.server_port}'
                return m.complete([{'role': 'user', 'content': message}], timeout=timeout)

            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with concurrent.futures.ThreadPoolExecutor(2) as pool:
                    first = [pool.submit(complete, 'slow', .7) for _ in range(2)]
                    self.assertTrue(both.wait(2))
                    for f in first:
                        with self.assertRaises(TimeoutError):
                            f.result(2)
                    self.assertEqual(complete('fast', .8), 'ok')
            finally:
                stop.set()
                server.shutdown()
                thread.join(2)

    def test_slots_are_shared_and_cover_body_after_caller_timeout(self):
        release, two, exceeded = (threading.Event() for _ in range(3))
        lock = threading.Lock()
        active = 0

        class Body(io.BytesIO):
            def close(self):
                nonlocal active
                try:
                    if not release.wait(4):
                        raise AssertionError('test release not set')
                    super().close()
                finally:
                    with lock:
                        active -= 1

        def open_body(*args, **kwargs):
            nonlocal active
            with lock:
                active += 1
                if active == 2:
                    two.set()
                if active > 2:
                    exceeded.set()
            return Body(ok().getvalue())

        kit_model = model
        with patch('market_model_transport._open', side_effect=open_body):
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                try:
                    # Two response close operations outlive their logical callers.
                    first = [pool.submit(kit_model().complete, MESSAGES, timeout=.5) for _ in range(2)]
                    self.assertTrue(two.wait(2))
                    for f in first:
                        with self.assertRaises(TimeoutError):
                            f.result(2)
                    with self.assertRaises(TimeoutError):
                        pool.submit(kit_model().complete, MESSAGES, timeout=.2).result(2)
                    self.assertFalse(exceeded.is_set(), 'a third wire request entered before body close')
                finally:
                    release.set()

    def test_retryable_statuses_back_off_with_jitter_then_succeed(self):
        errors = [HTTPError(BASE, status, '', {}, io.BytesIO()) for status in (429, 503)]
        with patch('market_model_transport._open', side_effect=[*errors, ok()]) as send, \
             patch('market_model_transport.random.uniform', return_value=.75) as jitter, \
             patch('market_model_transport.time.sleep') as pause:
            self.assertEqual(model().complete(MESSAGES), 'ok')
        self.assertEqual(send.call_count, 3)
        self.assertEqual([args.args[0] for args in pause.call_args_list], [.75, 1.5])
        self.assertEqual(jitter.call_count, 2)
        self.assertTrue(all(exc.fp.closed for exc in errors))

    def test_no_market_retries_for_external_or_nonretryable_errors(self):
        for market, code in ((False, 429), (True, 401)):
            exc = HTTPError(BASE, code, '', {}, io.BytesIO())
            target = 'market_model_transport._open' if market else 'urllib.request.urlopen'
            with patch(target, side_effect=exc) as send:
                with self.assertRaisesRegex(OSError, f'HTTP {code}'):
                    model(market).complete(MESSAGES)
            send.assert_called_once()

    def test_truncated_retryable_error_does_not_hide_status(self):
        broken = io.BytesIO()
        exc = HTTPError(BASE, 429, '', {}, broken)
        with patch.object(exc, 'read', side_effect=IncompleteRead(b'')), \
             patch('market_model_transport._open', side_effect=[exc, ok()]) as send, \
             patch('market_model_transport.time.sleep'):
            self.assertEqual(model().complete(MESSAGES), 'ok')
        self.assertEqual(send.call_count, 2)
        self.assertTrue(broken.closed)

    def test_retry_budget_starts_at_first_retryable_response(self):
        exc = HTTPError(BASE, 429, '', {}, io.BytesIO())

        def first(*args, **kwargs):
            if not exc.fp.closed:
                time.sleep(.25)
                raise exc
            return ok()

        with patch('market_model_transport._open', side_effect=first), \
             patch('market_model_transport._RETRY_BUDGET', .2), \
             patch('market_model_transport.random.uniform', return_value=.01):
            self.assertEqual(model().complete(MESSAGES, timeout=2), 'ok')

    def test_retry_that_finishes_after_budget_is_not_returned(self):
        exc = HTTPError(BASE, 429, '', {}, io.BytesIO())

        class Late(io.BytesIO):
            def read(self, *args):
                time.sleep(.25)
                return super().read(*args)

        with patch('market_model_transport._open', side_effect=[exc, Late(ok().getvalue())]), \
             patch('market_model_transport._RETRY_BUDGET', .2), \
             patch('market_model_transport.random.uniform', return_value=.01):
            with self.assertRaises(TimeoutError):
                model().complete(MESSAGES, timeout=2)

    def test_http_date_retry_after_outside_budget_is_not_retried(self):
        exc = HTTPError(BASE, 503, '', {'Retry-After': formatdate(time.time() + 120, usegmt=True)},
                        io.BytesIO(b'upstream 429'))
        with patch('market_model_transport._open', side_effect=[exc, ok()]) as send, \
             patch('market_model_transport.time.sleep'):
            with self.assertRaisesRegex(OSError, 'HTTP 503: upstream 429'):
                model().complete(MESSAGES)
        send.assert_called_once()

    def test_retry_after_outside_budget_is_not_retried(self):
        exc = HTTPError(BASE, 503, '', {'Retry-After': '120'},
                        io.BytesIO(b'upstream 429'))
        with patch('market_model_transport._open', side_effect=exc) as send:
            with self.assertRaisesRegex(OSError, 'HTTP 503: upstream 429'):
                model().complete(MESSAGES)
        send.assert_called_once()


if __name__ == '__main__':
    # Exercise the same transport installation function called by the launcher.
    install = getattr(records, 'install_market_transport', None)
    if install is not None:
        install(kit)
    unittest.main()
