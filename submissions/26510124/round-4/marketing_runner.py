"""Narrow live HTTP runner for model-forged marketing tools; no signer capability.

Like the official runner, this constrains cooperative generated code, not hostile Python.
Only scan GETs and one exact harness-approved forum POST are allowed.
"""
import ast
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_support import load_kit


def check_source(source):
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(n.name not in ('httpx', 'json') or n.asname for n in node.names):
                raise ValueError('Marketing logic imports only httpx and json, without aliases')
        if isinstance(node, ast.ImportFrom): raise ValueError('Use import httpx/json only')
        if isinstance(node, ast.Name) and node.id in ('open', 'eval', 'exec', 'compile', '__import__', 'getattr', 'setattr', 'globals', 'locals'):
            raise ValueError('Marketing logic cannot access files, processes or dynamic execution')
        if isinstance(node, ast.Attribute):
            if node.attr.startswith('_'): raise ValueError('No private runtime attributes')
            if isinstance(node.value, ast.Name) and node.value.id == 'httpx' and node.attr not in ('get', 'post'):
                raise ValueError('Marketing HTTP uses httpx.get/post only')
            if isinstance(node.value, ast.Name) and node.value.id == 'kit' and node.attr not in ('market', 'token', 'name'):
                raise ValueError('Marketing has no wallet or arbitrary kit capabilities')


class HTTPGuard:
    def __init__(self, market, mode, expected=None, deadline=0):
        self.origin = urlsplit(market)
        self.mode, self.expected, self.deadline = mode, expected, deadline
        self.posts = 0
        self.evidence = []

    def validate(self, method, url, body=None):
        u = urlsplit(str(url))
        if u.scheme != 'https' or u.netloc != self.origin.netloc:
            raise PermissionError('Marketing HTTP must use the registered market origin')
        if self.mode == 'scan' and method == 'GET' and u.path in ('/api/forum', '/api/inventory', '/api/restock'):
            return
        if (self.mode == 'publish' and method == 'POST' and u.path == '/api/forum'
                and not u.query and body == self.expected and isinstance(body, dict)
                and isinstance(body.get('text'), str) and 0 < len(body['text']) <= 160
                and self.posts == 0 and time.time() <= self.deadline):
            self.posts += 1  # Count before I/O; no automatic retry after an uncertain response.
            return
        raise PermissionError('Marketing may only read inventory/forum/time or publish one approved forum body')


def main():
    kit_module = load_kit(); runner = kit_module.forge_runner
    req = json.loads(sys.stdin.read()); folder = Path(sys.argv[1])
    source = (folder/'logic.py').read_text(); check_source(source)
    guard = HTTPGuard(req['market'], req['marketing_mode'], req.get('expected_body'), req.get('deadline', 0))
    import httpx
    original = httpx.HTTPTransport.handle_request
    def send(transport, request):
        body = json.loads(request.content) if request.method == 'POST' else None
        guard.validate(request.method, request.url, body)
        response = original(transport, request)
        response.read()
        try: data = response.json()
        except ValueError: data = None
        guard.evidence.append({'path': request.url.path, 'query': str(request.url.query.decode()),
                               'status': response.status_code, 'data': data, 'received_at': time.time()})
        return response
    httpx.HTTPTransport.handle_request = send
    perm = runner.parse_permission((folder/'permission.yml').read_text())['permission']
    runner.guard(perm, Path(req['root']), None, tuple(req.get('deny_ports', [])), tuple(req.get('deny_hosts', [])))
    kit = runner.Kit(req, perm, False)
    try:
        namespace = {'__name__': 'logic'}
        exec(compile(source, 'logic.py', 'exec'), namespace)
        namespace['run'](req.get('args', {}), kit)
        result = {'ok': True, 'result': {'http_evidence': guard.evidence}}
    except Exception as error:
        result = {'ok': False, 'error': type(error).__name__, 'result': {'http_evidence': guard.evidence}}
    print(runner.MARK + json.dumps(result, ensure_ascii=False))


if __name__ == '__main__': main()
