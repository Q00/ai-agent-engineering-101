"""[correction copy: PIN from scenario, sequenced fake responses, @SHA@ substitution, test.py vacuity mode] Offline vertical driver: 설치된 demand_bound_restock_100 logic.py 바이트(SHA 고정)를 공식 forge_runner.Kit/guard로 실행.
시장 HTTP는 httpx.post/get 가짜 응답, 지갑은 127.0.0.1 FakeRPC signer. 실제 네트워크 차단(127.0.0.1 외 connect 거부)."""
import sys, json, os, socket, threading, tempfile, hashlib, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
sc = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
ROOT = Path(sc['root']); SCRIPTS = ROOT.parents[2] / 'scripts' / 'round4'
TOOL = ROOT / 'tools' / 'demand_bound_restock_100'
PIN = sc['pin']  # correction: re-pinned per scenario to v2 installed SHA
src = (TOOL / 'logic.py').read_bytes(); assert hashlib.sha256(src).hexdigest() == PIN, 'installed logic changed'
sys.path.insert(0, str(SCRIPTS)); import forge_runner, httpx
real_connect = socket.socket.connect
def connect(self, addr):
    if not (isinstance(addr, tuple) and addr[0] in ('127.0.0.1', 'localhost')): raise PermissionError('offline: %r' % (addr,))
    return real_connect(self, addr)
socket.socket.connect = connect
pays = []
class RPC(BaseHTTPRequestHandler):
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['content-length'])))
        if b.get('op') == 'pay': pays.append({k: b.get(k) for k in ('to', 'wei', 'data', 'role', 'cap')})
        out = json.dumps({'result': '0x' + 'ab' * 32}).encode()
        self.send_response(200); self.send_header('content-length', str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = HTTPServer(('127.0.0.1', 0), RPC); threading.Thread(target=srv.serve_forever, daemon=True).start()
calls = []
def fake(method):
    def f(url, **kw):
        calls.append({'method': method, 'url': url, 'json': kw.get('json')})
        r = sc['market'].get(method + ' ' + url.split('ourolabs.ai')[-1]) or {'status': 404, 'body': {'error': 'not found'}}
        if isinstance(r, list): r = r.pop(0) if len(r) > 1 else r[0]
        return httpx.Response(r['status'], json=r['body'], request=httpx.Request(method, url))
    return f
httpx.post, httpx.get = fake('POST'), fake('GET')
tmp = Path(tempfile.mkdtemp(prefix='dbr_')); os.chdir(tmp)
for rel, body in sc.get('files', {}).items():
    p = tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(body), encoding='utf-8')
perm = forge_runner.parse_permission((TOOL / 'permission.yml').read_text(encoding='utf-8'))['permission']
SIGNER = 'http://127.0.0.1:%d' % srv.server_port
forge_runner.guard(perm, tmp, SIGNER)
kit = forge_runner.Kit({'market': 'https://market.ourolabs.ai', 'tokens': {'shop': 'TOK'}, 'entities': ['shop'],
                        'addresses': {'shop': '0x' + '5' * 40}, 'signer': SIGNER, 'cap': 'CAP'}, perm, False)
ns = {'__name__': 'logic'}; exec(compile(src.decode('utf-8'), 'logic.py', 'exec'), ns)
results = []
if sc.get('test_py_vacuity'):
    tns = {'__name__': 'test'}; exec(compile((TOOL / 'test.py').read_text(encoding='utf-8'), 'test.py', 'exec'), tns)
    tkit = forge_runner.Kit({'market': 'https://market.ourolabs.ai', 'tokens': {'shop': 'TOK'}, 'entities': ['shop'], 'addresses': {'shop': '0x' + '5' * 40}, 'signer': SIGNER, 'cap': 'CAP'}, perm, True)
    for label, code in (('installed', None), ('stub_always_pay', "P='x'\ndef run(a,k):\n    k.pay('0x'+'e'*40,'1','0x','shop'); return {'status':'settled'}"), ('stub_always_blocked', "P='x'\ndef run(a,k): return {'status':'blocked'}")):
        g = dict(ns) if code is None else {'__name__': 'stub'}
        if code: exec(code, g)
        try: tns['test'](g['run'], tkit); results.append({'label': label, 'test_passed': True})
        except BaseException as e: results.append({'label': label, 'test_passed': False, 'error': '%s: %s' % (type(e).__name__, e)})
for a in sc['calls']:
    a = dict(a)
    for k, v in list(a.items()):
        if v == '@SHA@': a[k] = next((x.get('sha256') for x in reversed(results) if isinstance(x, dict) and x.get('sha256')), None)
    try: results.append(ns['run'](a, kit))
    except BaseException as e: results.append({'exception': '%s: %s' % (type(e).__name__, e)})
files = sorted(p.relative_to(tmp).as_posix() for p in tmp.rglob('*') if p.is_file())
print('@@VERTICAL@@ ' + json.dumps({'results': results, 'market_calls': calls, 'pays': pays, 'files': files}, default=str))
