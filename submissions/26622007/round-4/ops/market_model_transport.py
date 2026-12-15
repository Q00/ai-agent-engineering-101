"""Round 4 market transport; external model providers use the original Kit path."""
import json
import random
import re
import socket
from contextlib import contextmanager
import threading
import time
from email.utils import parsedate_to_datetime
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib import error, request

_SLOTS = threading.BoundedSemaphore(2)
_QUEUE_SECONDS = 8
_SOCKET_SECONDS = 60
_MAX_ATTEMPTS = 3
_RETRY_BUDGET = 12
_STATUS_HINTS = {
    429: re.compile(r'already has 2 calls in flight', re.I),
    503: re.compile(r'upstream(?: HTTP)?[ :]+(429|502|503|504)\b', re.I),
}


def _retry_after(headers):
    value = (headers or {}).get('Retry-After', '').strip()
    if re.fullmatch(r'[0-9]+', value):
        return int(value) if len(value) <= 9 else float('inf')
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is not None:
            return max(0, date.timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return 0


def _check_deadline(deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError('market model response deadline expired')


@contextmanager
def _wire(deadline):
    """Cancel the socket across connect, TLS, headers, and body; never release a live slot."""
    lock = threading.Lock()
    sockets = []

    def interrupt():
        with lock:
            for sock in sockets:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def connect(address, timeout, source_address=None):
        # DNS does not have an interruptible stdlib API. In particular, do
        # not start a connection if resolution finishes after the deadline.
        failure = None
        _check_deadline(deadline)
        for af, kind, proto, _, addr in socket.getaddrinfo(*address, 0, socket.SOCK_STREAM):
            with lock:
                _check_deadline(deadline)
                sock = socket.socket(af, kind, proto)
                try:
                    # The duplicate survives TLS wrapping and HTTPConnection.close().
                    interrupt_fd = sock.dup()
                    sockets.append(interrupt_fd)
                except BaseException:
                    sock.close()
                    raise
            try:
                _check_deadline(deadline)
                sock.settimeout(max(.001, min(timeout, deadline - time.monotonic())))
                if source_address:
                    sock.bind(source_address)
                _check_deadline(deadline)
                sock.connect(addr)
                _check_deadline(deadline)
                return sock
            except OSError as exc:
                failure = exc
                sock.close()
                with lock:
                    sockets.remove(interrupt_fd)
                    interrupt_fd.close()
        _check_deadline(deadline)
        if failure is not None:
            raise failure
        raise OSError('market host did not resolve to a stream address')

    timer = threading.Timer(max(0, deadline - time.monotonic()), interrupt)
    timer.daemon = True
    timer.start()
    try:
        yield connect
    except (OSError, HTTPException, ValueError):
        _check_deadline(deadline)
        raise
    finally:
        timer.cancel()
        with lock:
            for sock in sockets:
                sock.close()
            sockets.clear()


def _open(req, timeout, connect):
    def factory(cls):
        def connection(*args, **kwargs):
            conn = cls(*args, **kwargs)
            conn._create_connection = connect
            return conn
        return connection

    class HTTP(request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(factory(HTTPConnection), req)

    class HTTPS(request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(factory(HTTPSConnection), req, context=self._context)

    return request.build_opener(HTTP(), HTTPS()).open(req, timeout=timeout)


@contextmanager
def _bounded_body(response, deadline):
    # urllib exposes the HTTPResponse directly on success and under HTTPError.fp
    # on failure. Interrupt the socket (not the file object's buffered read lock).
    with response:
        raw_response = response.fp if isinstance(response, error.HTTPError) else response
        buffered = getattr(raw_response, 'fp', None)
        sock = getattr(getattr(buffered, 'raw', None), '_sock', None)
        timer = None
        if sock is not None:
            def interrupt():
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(max(0, deadline - time.monotonic()), interrupt)
            timer.daemon = True
            timer.start()
        try:
            _check_deadline(deadline)
            yield response
            _check_deadline(deadline)
        except (OSError, ValueError, HTTPException):
            _check_deadline(deadline)
            raise
        finally:
            if timer is not None:
                timer.cancel()


def _failure(exc, deadline):
    try:
        with _bounded_body(exc, deadline):
            hint = _STATUS_HINTS[exc.code].search(exc.read(600).decode('utf-8', 'replace'))
    except (KeyError, OSError, HTTPException):
        hint = None
    code = exc.code
    # Keep only known classifications, never the provider's raw body.
    detail = ''
    if hint:
        detail = ': market concurrency limit' if code == 429 else ': upstream ' + hint[1]
    return OSError(f'HTTP {code}{detail}')


def install(kit):
    """Install before any Mind starts; the two wire slots are shared by all Kit models."""
    original = kit.Model.complete

    def complete(model, messages, max_tokens=4000, timeout=180):
        # Match the kit's built-in market branch, not models merely named "market".
        if model.ctx is None:
            return original(model, messages, max_tokens, timeout)

        def make_request():
            credential = next((t for t in model.ctx['tokens'].values() if t), '')
            return request.Request(
                model.base + '/chat/completions',
                data=json.dumps({'model': model.model, 'messages': messages, 'max_tokens': max_tokens}).encode(),
                headers={'authorization': 'Bearer ' + credential, 'content-type': 'application/json',
                         'user-agent': f'agent-market-kit/{kit.KIT_VERSION}'},
            )

        deadline = time.monotonic() + timeout
        req = make_request()
        result = {}

        def call():
            try:
                result['value'] = _request(req, deadline)
            except Exception as exc:
                result['error'] = exc

        worker = threading.Thread(target=call, daemon=True)
        worker.start()
        worker.join(max(0, deadline - time.monotonic()))
        if worker.is_alive():
            # A stuck socket can outlive its caller; only the I/O thread releases the slot.
            raise TimeoutError(f'the model did not answer within {timeout} s')
        if 'error' in result:
            raise result['error']
        return result['value']

    kit.Model.complete = complete


def _request(req, deadline):
    retry_deadline = None
    previous = None
    for attempt in range(_MAX_ATTEMPTS):
        end = deadline if attempt == 0 else retry_deadline
        wait = min(_QUEUE_SECONDS, end - time.monotonic())
        if wait <= 0 or not _SLOTS.acquire(timeout=wait):
            if previous is not None:
                raise previous
            raise TimeoutError('market model slot wait expired')
        try:
            remaining = end - time.monotonic()
            if remaining <= 0:
                if previous is not None:
                    raise previous
                raise TimeoutError('market model slot wait expired')
            with _wire(end) as connect:
                try:
                    response = _open(req, min(_SOCKET_SECONDS, remaining), connect)
                    with response:
                        data = json.load(response)
                    content = data['choices'][0]['message'].get('content') or ''
                    _check_deadline(end)
                    return content
                except error.HTTPError as exc:
                    retryable = exc.code in (429, 503)
                    minimum = _retry_after(exc.headers) if retryable else 0
                    if retryable and attempt == 0:
                        retry_deadline = min(deadline, time.monotonic() + _RETRY_BUDGET)
                    previous = _failure(exc, retry_deadline if retryable else end)
                    if not retryable:
                        raise previous from None
        finally:
            _SLOTS.release()

        if attempt + 1 == _MAX_ATTEMPTS:
            break
        pause = minimum + random.uniform(.5, 1) * (2 ** attempt)
        if time.monotonic() + pause >= retry_deadline:
            break
        time.sleep(pause)
    raise previous
