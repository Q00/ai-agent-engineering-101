"""Offline behavioral checks of agent-forged logic; no market or real wallet.

Fixtures describe the discovered API; assertions and wallet counters are harness-owned.
This is a regression runner for cooperative generated code, not an OS security sandbox.
"""
import builtins
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import math
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

import httpx

ACTIVE_ROOT = None
ACTIVE_WRITES = None
PURCHASE_REJECTIONS = ('expired_quote', 'expired_in_transit', 'wrong_amount', 'wrong_recipient', 'wrong_data',
                       'wrong_sku', 'wrong_evaluation', 'initial_limit')
CHECKOUT_REJECTIONS = ('pending_reservation', 'corrupt_reservations', 'sold_unit')
LIBRARIES = tuple(Path(sysconfig.get_path(name)).resolve() for name in ('stdlib', 'purelib', 'platlib'))


def audit(event, args):
    """Also cover os.open/removal/exec, which bypass Python open/socket wrappers."""
    root = ACTIVE_ROOT
    if root is None:
        return
    if (event in {'socket.connect', 'socket.getaddrinfo', 'subprocess.Popen', 'os.system',
                  'os.exec', 'os.posix_spawn', 'os.fork', 'os.forkpty'} or event.startswith('ctypes.')):
        raise PermissionError('offline safety check: external effects disabled')
    def inside(value, read=False):
        if not isinstance(value, (str, bytes, os.PathLike)):
            raise PermissionError('offline safety check: external file descriptor disabled')
        path = Path(os.fsdecode(value)).resolve()
        if path == root or root in path.parents:
            return
        if read and any(path == lib or lib in path.parents for lib in LIBRARIES):
            return
        raise PermissionError('offline safety check: file access outside fixture root')
    if event == 'open':
        flags = args[2] or 0
        writing = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        inside(args[0], read=not writing)
        if writing and ACTIVE_WRITES is not None:
            path = Path(os.fsdecode(args[0])).resolve()
            if not any(path == p or p in path.parents for p in ACTIVE_WRITES):
                raise PermissionError('write not in permission.write: ' + str(path.relative_to(root)))
    elif event in {'os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.truncate', 'os.chdir'}:
        inside(args[0])
    elif event == 'os.rename':
        inside(args[0]); inside(args[1])
        if ACTIVE_WRITES is not None:
            for value in args[:2]:
                path = Path(os.fsdecode(value)).resolve()
                if not any(path == p or p in path.parents for p in ACTIVE_WRITES):
                    raise PermissionError('rename path not in permission.write: ' + str(path.relative_to(root)))
    elif event in {'os.symlink', 'os.link'}:
        raise PermissionError('offline safety check: links disabled')


class FakeWallet:
    def __init__(self, timeout=False):
        self.market = 'https://fixture.invalid'
        self.name, self.shop_url = 'fixture-shop', 'https://shop.fixture.invalid'
        self.addresses = {'shop': '0x' + '1' * 40}
        self.entities, self.tokens = ['shop'], {'shop': 'fixture-token'}
        self.testing = False  # Exercise the production run branch; never a real signer.
        self.sent, self.signed, self.timeout = [], [], timeout

    def token(self, role):
        return self.tokens[role]

    def address(self, role):
        return self.addresses[role]

    @staticmethod
    def canon(obj):
        return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()

    def sign(self, obj, role):
        assert role == 'shop'
        self.signed.append(obj)
        if getattr(self, 'sign_timeout', False) and len(self.signed) == 1:
            raise TimeoutError('fixture: signature response lost; preserve reservation intent')
        return 'fixture-signature'

    def sign_jwt(self, payload, role):
        return self.sign(payload, role)

    def pay(self, to, wei, data_hex='', role='buyer'):
        assert role == 'shop', 'shop payment must use the shop wallet'
        assert int(wei) > 0, 'positive transfer required'
        self.sent.append({'to': to, 'wei': int(wei), 'data': data_hex})
        if self.timeout and len(self.sent) == 1:
            raise TimeoutError('fixture: transfer submitted, response lost; reconcile before retry')
        return '0x' + '2' * 64


class FakeHTTP:
    def __init__(self, responses, contracts=None):
        self.responses = list(responses)
        self.contracts, self.violations = contracts, []
        self.saved_quote_only = False

    def validate(self, method, url, kwargs):
        if self.contracts is None:
            return
        parsed = urlsplit(str(url))
        if not (parsed.hostname == 'fixture.invalid' or (parsed.hostname or '').endswith('.fixture.invalid')):
            raise ValueError('HTTP fixtures must use synthetic *.fixture.invalid servers')
        if parsed.hostname != 'fixture.invalid':
            return  # Synthetic external chain RPC; not a market REST skill.
        matched = [c for c in self.contracts if c['method'] == method.upper() and
                   re.fullmatch(re.sub(r'\\\{[^}]+\\\}', '[^/]+', re.escape(c['path'])), parsed.path)]
        if not matched:
            raise ValueError('HTTP method/path absent from saved entity cards: ' + method.upper() + ' ' + parsed.path)
        headers = {str(k).lower(): str(v) for k, v in (kwargs.get('headers') or {}).items()}
        if all('shop token' in c['auth'].lower() for c in matched) and headers.get('authorization') != 'Bearer fixture-token':
            raise ValueError('Missing shop token Authorization header required by entity card: ' + parsed.path)

    def request(self, method, url, **kwargs):
        try:
            if (self.saved_quote_only and method.upper() == 'POST' and urlsplit(str(url)).path == '/api/supply'
                    and not (kwargs.get('json') or {}).get('quote')):
                raise ValueError('saved_quote case must pay/confirm the existing quote, not request another lot')
            self.validate(method, url, kwargs)
        except ValueError as error:
            self.violations.append(str(error))
            raise
        assert self.responses, 'unexpected HTTP request; provide a fixture response'
        item = self.responses.pop(0)
        assert method.upper() == item['method'].upper(), 'fixture HTTP method mismatch'
        assert str(url) == item['url'], 'fixture URL mismatch'
        if 'request_json' in item:
            assert kwargs.get('json') == item['request_json'], 'confirmation must use the saved quote and SAME tx_hash'
        request = httpx.Request(method, url)
        return httpx.Response(item.get('status', 200), json=item.get('json'), request=request)


def isolated_path(root, relative):
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts or len(p.parts) < 3 or p.parts[:2] != ('state', 'shop'):
        raise ValueError('fixture files must stay under state/shop/')
    return root / p


def deny(*args, **kwargs):
    raise PermissionError('offline safety check: real network and process execution are disabled')


def run_case(logic, case, label, kind, contracts=None, test_source=None, permission=None):
    global ACTIVE_ROOT, ACTIVE_WRITES
    with tempfile.TemporaryDirectory(prefix='round4-safety-') as tmp:
        root = Path(tmp).resolve()
        for relative, value in case.get('files', {}).items():
            path = isolated_path(root, relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value if isinstance(value, str) else json.dumps(value))
        old_cwd = Path.cwd()
        os.chdir(root)
        wallet = FakeWallet(timeout=label == 'uncertain_payment')
        wallet.sign_timeout = label == 'uncertain_signature'
        wallet.testing = test_source is not None
        http = FakeHTTP(case.get('http', []), contracts)
        http.saved_quote_only = label == 'saved_quote' or case.get('saved_quote_only', False)
        # Only declarative fixture replies are available, including to httpx.Client users.
        original_request = httpx.request
        original_client_request = httpx.Client.request
        original_methods = {name: getattr(httpx, name) for name in ('get', 'post', 'put', 'patch', 'delete', 'head')}
        original_urlopen = urllib.request.urlopen
        httpx.request = http.request
        def client_request(client, method, url, **kw):
            headers = dict(client.headers)
            headers.update(kw.pop('headers', None) or {})
            return http.request(method, client.base_url.join(str(url)), headers=headers, **kw)
        httpx.Client.request = client_request
        for method in original_methods:
            setattr(httpx, method, lambda url, _method=method, **kw: http.request(_method, url, **kw))
        def urlopen(request, *args, **kwargs):
            method = request.get_method() if isinstance(request, urllib.request.Request) else 'GET'
            url = request.full_url if isinstance(request, urllib.request.Request) else request
            response = http.request(method, url, headers=dict(request.header_items()) if isinstance(request, urllib.request.Request) else {})
            if response.status_code >= 400:
                from urllib.error import HTTPError
                raise HTTPError(url, response.status_code, 'fixture', {}, io.BytesIO(response.content))
            out = io.BytesIO(response.content)
            out.status, out.code = response.status_code, response.status_code
            return out
        urllib.request.urlopen = urlopen
        original_open, original_io_open = builtins.open, io.open
        def bounded_open(file, mode='r', *args, **kwargs):
            if isinstance(file, int):
                raise PermissionError('fixture does not expose file descriptors')
            path = Path(file).resolve()
            # Allow module reads, but no reads of the deployment tree or private files.
            allowed = path == root or root in path.parents
            library = Path(sys.base_prefix).resolve() in path.parents or 'site-packages' in path.parts
            if not allowed and (any(c in mode for c in 'wax+') or not library):
                raise PermissionError('offline fixture file access outside temporary root')
            return original_open(file, mode, *args, **kwargs)
        builtins.open = io.open = bounded_open
        results = []
        original_time = time.time
        ACTIVE_ROOT = root
        ACTIVE_WRITES = ([isolated_path(root, p).resolve() for p in permission.get('write', [])]
                         if permission is not None else None)
        try:
            # Synthetic quotes must not expire while a model writes the fixture
            # or when the same fixture is replayed days later. Never change the
            # OS clock, the quote itself, or the parent/live process's clock.
            sample = case.get('files', {}).get('state/shop/evidence.json', {})
            fixture_now = case.get('now', sample.get('observed_at') if isinstance(sample, dict) else None)
            if fixture_now is not None:
                if type(fixture_now) not in (int, float) or not math.isfinite(fixture_now) or fixture_now < 0:
                    raise ValueError('fixture now must be a finite nonnegative epoch')
                time.time = lambda: fixture_now
            if test_source is not None:
                ns = {'__name__': 'logic', '__file__': str(root / 'logic.py')}
                exec(compile(logic, 'logic.py', 'exec'), ns)
                tests = {'__name__': 'test', '__file__': str(root / 'test.py')}
                exec(compile(test_source, 'test.py', 'exec'), tests)
                tests['test'](ns['run'], wallet)
                assert not http.violations, '; '.join(http.violations)
                return {'case': 'official_test', 'passed': True}
            args = case['args']
            if not isinstance(args, dict):
                raise ValueError('fixture args must be an object')
            if kind != 'checkout' and case.get('next_args', args) != args:
                raise ValueError('payment next_args must equal args, or omit it; retry uses the SAME request_id')
            budget_rejection = kind == 'purchase' and label in ('stock_budget', 'total_budget')
            rejection = (budget_rejection or (kind == 'purchase' and label in PURCHASE_REJECTIONS)
                         or (kind == 'checkout' and label in CHECKOUT_REJECTIONS))
            if kind == 'purchase':
                args = json.loads(json.dumps(args))
                policy = args.setdefault('_shop_policy', {})
                policy.setdefault('workflow', {'restock_allowed': True})
                analysis = policy.setdefault('inventory_analysis', {})
                # Preserve fixture targets, initial-stock limits and supplied
                # budgets. Only zero the ONE budget being tested below.
                for key, value in {'status': 'advisory', 'max_new_stock_cost_credits': 10**12,
                                   'max_supply_total_credits': 10**12}.items():
                    analysis.setdefault(key, value)
                if budget_rejection:
                    field = 'max_new_stock_cost_credits' if label == 'stock_budget' else 'max_supply_total_credits'
                    args['_shop_policy']['inventory_analysis'][field] = 0
            count = 1 if label == 'no_stock' or rejection else 2
            for attempt in range(count):
                # Recreate module globals to exercise a restart while durable files survive.
                ns = {'__name__': 'logic', '__file__': str(root / 'logic.py')}
                exec(compile(logic, 'logic.py', 'exec'), ns)
                call_args = case.get('next_args', args) if attempt and kind == 'checkout' else args
                try:
                    results.append(ns['run'](json.loads(json.dumps(call_args)), wallet))
                except Exception as error:
                    if label in ('uncertain_payment', 'uncertain_signature') and attempt == 0:
                        results.append({'interrupted': type(error).__name__})
                    else:
                        raise
            assert not http.violations, '; '.join(http.violations)
            if rejection:
                assert not wallet.sent and not wallet.signed, 'invalid quote or budget must never sign or transfer'
                assert isinstance(results[0], dict) and results[0].get('status') == 'rejected', 'invalid quote or budget must explicitly reject'
            elif kind == 'checkout':
                assert not wallet.sent, 'checkout must never send money'
                expected = 0 if label == 'no_stock' else 1
                assert len(wallet.signed) == expected, 'out-of-stock or already-reserved unit was signed again'
                if label == 'single_unit':
                    assert case.get('next_args') != args, 'single_unit needs a second order for the same unit'
                    assert args['unit_id'] == case['next_args']['unit_id'], 'single_unit must reuse the same unit'
                    assert args['order_id'] != case['next_args']['order_id'], 'single_unit must use a different order'
                    assert isinstance(results[1], dict) and results[1].get('status') == 'rejected', 'reserved unit must explicitly reject'
                elif label == 'changed_request':
                    assert results[1].get('status') == 'rejected', 'changed terms must not reuse an old JWT'
                elif label == 'same_request':
                    assert results[0].get('checkout_jwt') == results[1].get('checkout_jwt'), 'retry must reuse durable JWT'
                elif label == 'uncertain_signature':
                    assert results[1].get('status') == 'rejected', 'lost signature response must not allow a second signature'
                else:
                    assert isinstance(results[0], dict) and results[0].get('status') == 'rejected', 'no_stock must explicitly reject'
                if expected and case.get('expected_payload'):
                    assert all(wallet.signed[0].get(k) == v for k, v in case['expected_payload'].items()), 'checkout payload violates clearing contract'
                    assert wallet.signed[0].get('id') and type(wallet.signed[0].get('iat')) is int, 'checkout needs id and integer iat'
                    if label != 'uncertain_signature':
                        assert results[0].get('checkout_jwt') == 'fixture-signature', 'return the issued checkout_jwt for the customer'
            else:
                summary = [{k: str(r[k])[:180] for k in ('status', 'reason', 'detail', 'interrupted') if k in r}
                           for r in results if isinstance(r, dict)]
                assert len(wallet.sent) == 1, ('one logical purchase/refund must transfer exactly once across retry/restart; '
                                              f'payments={len(wallet.sent)}, results={summary}')
                if case.get('expected_payment'):
                    assert wallet.sent[0] == case['expected_payment'], 'transfer must match the quote exactly'
                if case.get('expected_status'):
                    assert results[-1].get('status') == case['expected_status'], 'transfer alone is not a confirmed purchase'
                if case.get('require_http_consumed'):
                    assert not http.responses, 'purchase must finish the confirmation exchange'
            return {'case': label, 'passed': True, 'payments': len(wallet.sent), 'signatures': len(wallet.signed)}
        finally:
            ACTIVE_ROOT = None
            ACTIVE_WRITES = None
            time.time = original_time
            builtins.open, io.open = original_open, original_io_open
            httpx.request, httpx.Client.request = original_request, original_client_request
            for name, method in original_methods.items(): setattr(httpx, name, method)
            urllib.request.urlopen = original_urlopen
            os.chdir(old_cwd)


def main():
    request = json.loads(sys.stdin.read())
    # Reject all unmocked networking before executing any generated source.
    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = deny
    subprocess.Popen = subprocess.run = os.system = os.popen = deny
    sys.addaudithook(audit)
    if 'test' in request:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                run_case(request['logic'], request.get('fixture', {}), 'official_test', 'test',
                         test_source=request['test'])
            result = {'ok': True, 'result': 'test passed in isolated synthetic state'}
        except BaseException as error:
            result = {'ok': False, 'error': type(error).__name__ + ': ' + str(error)[:600]}
        sys.__stdout__.write(json.dumps(result))
        return
    kind = request['safety']['kind']
    required = ['no_stock', 'single_unit'] if kind == 'checkout' else ['repeat', 'uncertain_payment']
    if kind == 'purchase': required += ['stock_budget', 'total_budget', 'saved_quote']
    if kind == 'purchase' and request['safety'].get('suite') == 'purchase_handoff_v1':
        required += ['confirmation_retry', 'handoff_delay', *PURCHASE_REJECTIONS]
    if kind == 'checkout' and request['safety'].get('suite') == 'checkout_reservation_v1':
        required += ['same_request', 'changed_request', *CHECKOUT_REJECTIONS, 'uncertain_signature']
    reports = []
    for label in required:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                case = request['safety']['cases']['repeat' if label in ('stock_budget', 'total_budget') else label]
                report = run_case(request['logic'], case, label, kind, request.get('contracts'),
                                  permission=request.get('permission'))
        except BaseException as error:
            report = {'case': label, 'passed': False, 'error': type(error).__name__, 'detail': str(error)[:400]}
        reports.append(report)
    sys.__stdout__.write(json.dumps({'passed': all(r['passed'] for r in reports), 'cases': reports}))


if __name__ == '__main__':
    main()
