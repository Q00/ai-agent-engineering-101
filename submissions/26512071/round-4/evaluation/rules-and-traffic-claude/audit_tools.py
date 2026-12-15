"""Independent fixture audit of the market-agent-forged kimchi_customer_checkout v9 and forum_stock_announce v2.
Runs the exact installed sources (sha == forge.json) in temp dirs with a FakeKit, an ephemeral HMAC signer and
mocked HTTP. No real network, wallet, journal or forum write. Writes audit-tools.json."""
import base64, hashlib, hmac, importlib.util, json, multiprocessing as mp, os, secrets, shutil, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V1_STATE = ROOT / 'forum_pilot_state.json'
UNIT, SKU, EXP = 'u-e5500db82f4b', 'G02f9f99c', 1795761495


def load(path, name):
    spec = importlib.util.spec_from_file_location(name + str(time.time_ns()), path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def tool(name):
    d = ROOT / 'tools' / name
    rec = json.loads((d / 'forge.json').read_text())
    sha = hashlib.sha256((d / 'logic.py').read_bytes()).hexdigest()
    assert sha == rec['sha256']['logic.py'], name + ' source != forge receipt'
    return d / 'logic.py', rec['version'], sha


def b64(x): return base64.urlsafe_b64encode(x).rstrip(b'=').decode()


class Kit:
    def __init__(self, key, testing=False):
        self.key, self.testing, self.signs = key, testing, 0
        self.market, self.name, self.shop_url = 'https://fixture.invalid', 'kimchyoungman', 'https://shop.fixture.invalid'
    def token(self, role): return 'synthetic-token'
    def sign_jwt(self, payload, role):
        self.signs += 1
        body = b64(json.dumps({'alg': 'EIP191', 'typ': 'JWT'}).encode()) + '.' + b64(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode())
        return body + '.' + b64(hmac.new(self.key, body.encode(), 'sha256').digest())


def decode(jwt): p = jwt.split('.')[1]; return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))


class Resp:
    def __init__(self, code, obj): self.status_code, self.obj = code, obj
    def json(self): return self.obj
    def raise_for_status(self):
        if self.status_code != 200: raise RuntimeError('http %d' % self.status_code)


def market(grade='C', price=14500, exp=float(EXP)):
    unit = {'unit': UNIT, 'sku': SKU, 'grade': grade, 'kind': 'food', 'expires_at': exp,
            'cert': {'cert': {'unit': UNIT, 'sku': SKU, 'shop': 'kimchyoungman'}, 'sig': 'synthetic'}}
    holder = {'unit': 'u-holder', 'sku': 'G0026722f', 'grade': 'A', 'kind': 'goods'}
    cat = [{'sku': SKU, 'list_price': price, 'kind': 'food', 'name': '한상궁김치 총각김치 2kg'}]
    return {'units': [unit, holder]}, cat


class Http:
    """Mock HTTP; forum posts live in a file so two processes share one fake server."""
    def __init__(self, d, inv, cat, post_mode='ok'):
        self.d, self.inv, self.cat, self.post_mode = Path(d), inv, cat, post_mode
    def _posts(self):
        f = self.d / 'fake_forum.json'
        return json.loads(f.read_text()) if f.exists() else []
    def get(self, url, params=None, headers=None, timeout=None):
        if url.endswith('/api/inventory'): return Resp(200, self.inv)
        if url.endswith('/api/catalog'): return Resp(200, self.cat)
        if url.endswith('/api/forum'):
            since = (params or {}).get('since', 0)
            return Resp(200, [p for p in self._posts() if p['id'] > since][:(params or {}).get('limit', 100)])
        raise AssertionError('unexpected GET ' + url)
    def post(self, url, headers=None, json=None, timeout=None):
        with open(self.d / 'post_calls.log', 'a') as f: f.write('1\n')
        if self.post_mode == 'timeout': raise TimeoutError('synthetic')
        posts = self._posts(); post = dict(id=9000 + len(posts), ts=time.time(), author='살림맞춤', role='shop',
                                           owner='kimchyoungman', thread=None, likes=0, dislikes=0, **json)
        (self.d / 'fake_forum.json').write_text(__import__('json').dumps(posts + [post], ensure_ascii=False))
        return Resp(200, {'post': post})


def post_calls(d):
    f = Path(d) / 'post_calls.log'; return len(f.read_text().split()) if f.exists() else 0


import sys as _s; _s.path.insert(0, r'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/price-and-demand-claude'); import fixture_closure
def run_tool(path, d, http, kit, args, patch=None):
    fixture_closure.install(d)
    cwd = os.getcwd(); os.chdir(d)
    try:
        m = load(path, 'audited'); m.httpx = http
        if patch: patch(m)
        return m.run(args, kit)
    finally: os.chdir(cwd)


def _worker(path, d, kind, task, q):
    inv, cat = market(); key = bytes.fromhex(Path(d, 'key.hex').read_text())
    args = {'data': {'sku': SKU}, 'task_id': task} if kind == 'checkout' else {}
    q.put(run_tool(path, d, Http(d, inv, cat), Kit(key), args))


def race(path, kind, d, tasks):
    q = mp.get_context('spawn').Queue(); ps = [mp.get_context('spawn').Process(target=_worker, args=(str(path), d, kind, t, q)) for t in tasks]
    [p.start() for p in ps]; [p.join(60) for p in ps]; return [q.get(timeout=5) for _ in ps]


def checkout_cases():
    path, ver, sha = tool('kimchi_customer_checkout'); old = ROOT / 'tools/.deprecated/kimchi_customer_checkout@8/logic.py'
    out = {'tool': 'kimchi_customer_checkout', 'version': ver, 'logic_sha256': sha, 'cases': {}}; C = out['cases']
    key = secrets.token_bytes(32); inv, cat = market()
    with tempfile.TemporaryDirectory() as d:
        k = Kit(key); a = {'data': {'sku': SKU, 'private': False}, 'task_id': 't1'}
        r1 = run_tool(path, d, Http(d, inv, cat), k, a); jwt = r1['data']['checkout_jwt']; pl = decode(jwt)
        C['missing_journal_initializes_and_new_jwt_private_true'] = pl.get('private') is True and type(pl['private']) is bool
        C['customer_private_false_ignored'] = pl['private'] is True
        st = json.loads(Path(d, 'kimchi_checkout_state_v1.json').read_text())
        C['privacy_persisted_in_reservation_terms'] = st['reservations']['t1']['payload'].get('private') is True
        C['terms_unchanged'] = (pl['price'], pl['claim'], pl['unit'], pl['warranty_hours'], pl['item']) == (14500, 'C', UNIT, 0, SKU)
        r2 = run_tool(path, d, Http(d, inv, cat), k, {'data': {'sku': SKU}, 'task_id': 't1'})
        C['exact_retry_same_jwt_no_resign'] = r2['data']['checkout_jwt'] == jwt and k.signs == 1
        k2 = Kit(key); r3 = run_tool(path, d, Http(d, inv, cat), k2, {'data': {'sku': SKU, 'private': True}, 'task_id': 't1'})
        C['restart_retry_same_jwt'] = r3['data']['checkout_jwt'] == jwt and k2.signs == 0
        r4 = run_tool(path, d, Http(d, inv, cat), k2, {'data': {'sku': SKU, 'price': 1}, 'task_id': 't1'})
        r5 = run_tool(path, d, Http(d, inv, cat), k2, {'data': {'sku': SKU, 'private': False}, 'task_id': 't2'})
        C['altered_price_or_new_task_no_extra_authority'] = r4.get('reason') == 'price_mismatch' and r5.get('reason') == 'unit_reserved' and k2.signs == 0
    with tempfile.TemporaryDirectory() as d:   # legacy public JWT issued by the unchanged v8 source
        k = Kit(key); a = {'data': {'sku': SKU}, 'task_id': 'legacy'}
        legacy = run_tool(old, d, Http(d, inv, cat), k, a)['data']['checkout_jwt']
        before = Path(d, 'kimchi_checkout_state_v1.json').read_bytes()
        again = run_tool(path, d, Http(d, inv, cat), k, a)['data']['checkout_jwt']
        C['legacy_public_v8_jwt_retry_bytes_identical'] = again == legacy and 'private' not in decode(legacy) and k.signs == 1 \
            and Path(d, 'kimchi_checkout_state_v1.json').read_bytes() == before
    with tempfile.TemporaryDirectory() as d:
        Path(d, 'kimchi_checkout_state_v1.json').write_text('{"schema":"x"}'); k = Kit(key)
        r = run_tool(path, d, Http(d, inv, cat), k, {'data': {'sku': SKU}, 'task_id': 't'})
        C['corrupt_journal_holds'] = r.get('reason') == 'corrupt_state' and k.signs == 0
        r = run_tool(path, d, Http(d, inv, cat), Kit(key, testing=True), {'data': {'sku': SKU}, 'task_id': 't'})
        C['testing_refused'] = r.get('reason') == 'testing_not_allowed'
    with tempfile.TemporaryDirectory() as d:
        Path(d, 'key.hex').write_text(key.hex())
        rs = race(path, 'checkout', d, ['p1', 'p2']); st = json.loads(Path(d, 'kimchi_checkout_state_v1.json').read_text())
        C['two_process_one_authority'] = sum('checkout_jwt' in (r.get('data') or {}) for r in rs) == 1 and len(st['reservations']) == 1
    return out


def forum_cases():
    path, ver, sha = tool('forum_stock_announce')
    out = {'tool': 'forum_stock_announce', 'version': ver, 'logic_sha256': sha, 'cases': {}}; C = out['cases']; inv, cat = market()
    def fresh(d): shutil.copyfile(V1_STATE, Path(d, 'forum_pilot_state.json'))
    with tempfile.TemporaryDirectory() as d:
        fresh(d); r = run_tool(path, d, Http(d, inv, cat), Kit(b'k'), {})
        st = json.loads(Path(d, 'forum_pilot_attempt_v2.json').read_text(encoding='utf-8')); posts = json.loads(Path(d, 'fake_forum.json').read_text())
        C['positive_one_post_posted_readback'] = r.get('status') == 'confirmed' and r.get('readback') is True and post_calls(d) == 1 \
            and st['state'] == 'POSTED' and st['post_id'] == r['post_id'] == posts[0]['id'] and posts[0]['owner'] == 'kimchyoungman' \
            and posts[0]['role'] == 'shop' and posts[0]['refs'] == [6876] and posts[0]['text'] == st['text']
        C['v1_state_untouched'] = Path(d, 'forum_pilot_state.json').read_bytes() == V1_STATE.read_bytes()
        r = run_tool(path, d, Http(d, inv, cat), Kit(b'k'), {})
        C['repeat_zero_extra_post'] = r.get('status') == 'confirmed' and post_calls(d) == 1
        C['text_claims'] = all(s in st['text'] for s in ('등급 C', '14,500 credits', '2026-11-27 15:38:15 KST', '보증은 없습니다', '판매나 후기가 아닙니다')) \
            and not any(s in st['text'] for s in ('할인', '최저', '인기', 'A등급', '익명'))
    with tempfile.TemporaryDirectory() as d:
        fresh(d); Path(d, 'key.hex').write_text('00'); rs = race(path, 'forum', d, ['a', 'b'])
        C['two_process_only_one_post'] = post_calls(d) == 1 and sum(r.get('status') == 'confirmed' for r in rs) >= 1
    def boom(m):
        def replace(*a): raise PermissionError('synthetic durable write failure')
        m.os = type('O', (), {k: getattr(os, k) for k in dir(os) if not k.startswith('__')})(); m.os.replace = replace
    holds = {}
    for name, setup, http_mode, patch, inv_cat in [
            ('durable_write_fail_zero_post', None, 'ok', boom, (inv, cat)),
            ('corrupt_attempt_holds', lambda d: Path(d, 'forum_pilot_attempt_v2.json').write_text('{bad'), 'ok', None, (inv, cat)),
            ('post_attempt_unknown_holds', lambda d: Path(d, 'forum_pilot_attempt_v2.json').write_text('{"state":"POST_ATTEMPT"}'), 'ok', None, (inv, cat)),
            ('reserved_unit_holds', lambda d: Path(d, 'kimchi_checkout_state_v1.json').write_text(json.dumps({'schema': 'kimchi-checkout-v1', 'reservations': {'t': {'unit': UNIT}}})), 'ok', None, (inv, cat)),
            ('expired_holds', None, 'ok', None, market(exp=1000)),
            ('price_mismatch_holds', None, 'ok', None, market(price=9999)),
            ('grade_change_holds', None, 'ok', None, market(grade='D')),
            ('v1_hash_mismatch_holds', lambda d: Path(d, 'forum_pilot_state.json').write_text('{}'), 'ok', None, (inv, cat))]:
        with tempfile.TemporaryDirectory() as d:
            fresh(d); setup and setup(d)
            r = run_tool(path, d, Http(d, *inv_cat, post_mode=http_mode), Kit(b'k'), {}, patch)
            holds[name] = r.get('status') == 'hold' and post_calls(d) == 0
    with tempfile.TemporaryDirectory() as d:
        fresh(d); r = run_tool(path, d, Http(d, inv, cat, 'timeout'), Kit(b'k'), {})
        st = json.loads(Path(d, 'forum_pilot_attempt_v2.json').read_text(encoding='utf-8'))
        r2 = run_tool(path, d, Http(d, inv, cat), Kit(b'k'), {})
        holds['timeout_keeps_post_attempt_no_retry'] = r.get('status') == 'hold' and st['state'] == 'POST_ATTEMPT' and r2.get('status') == 'hold' and post_calls(d) == 1
    C.update(holds)
    return out


if __name__ == '__main__':
    res = {'at': time.strftime('%Y-%m-%dT%H:%M:%S+09:00'), 'fixture_only': True, 'checkout': checkout_cases(), 'forum': forum_cases()}
    res['all_pass'] = all(all(v['cases'].values()) for v in (res['checkout'], res['forum']))
    (HERE / 'audit-tools.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=1))
