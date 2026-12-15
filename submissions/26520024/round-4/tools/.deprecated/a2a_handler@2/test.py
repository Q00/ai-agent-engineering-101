import json, base64, types

NOW = 1795523967


def test(run, kit):
    g = run.__globals__
    store = {'P': {'G_RAMEN': {'ask': 5200, 'floor': 4500, 'list_price': 6000},
                   'G_TISSUE': {'ask': 11000, 'floor': 9800, 'list_price': 13000}}}
    units = [
        {'unit': 'R1', 'sku': 'G_RAMEN', 'name': '프리미엄 라면 5개입', 'category': '면류', 'grade': 'B', 'expires': NOW + 48 * 3600 + 60, 'cost': 3000, 'cert': 'cert-r1'},
        {'unit': 'T1', 'sku': 'G_TISSUE', 'name': '특품 두루마리 휴지 30롤', 'category': '생활용품', 'grade': 'C', 'cost': 8000},
        {'unit': 'T2', 'sku': 'G_TOWEL', 'name': '키친타월', 'category': '생활용품', 'grade': 'A', 'cost': 5000},
        {'unit': 'X1', 'sku': 'G_TOFU', 'name': '두부', 'category': '두부류', 'grade': 'A', 'expires': NOW + 30 * 3600},
    ]

    class R:
        def __init__(s, code, body):
            s.status_code = code
            s.body = body
            s.headers = {}

        def json(s):
            return s.body

    def fake_get(url, **kw):
        if url.endswith('/api/inventory'):
            return R(200, {'now': NOW, 'units': units})
        if url.endswith('/api/restock'):
            return R(200, {'now': NOW})
        return R(404, {})

    def fake_load(path, default):
        return json.loads(json.dumps(store.get(path, default)))

    def fake_save(path, obj):
        store[path] = json.loads(json.dumps(obj))
        return True

    def enc(o):
        return base64.urlsafe_b64encode(json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).decode().rstrip('=')

    class K:
        market = 'http://fake.market'
        name = '정직한 Daintlab마트'
        shop_url = 'https://shop.example'
        testing = True

        def __init__(s):
            s.roles = []

        def token(s, role):
            return 'tok'

        def sign_jwt(s, payload, role):
            s.roles.append(role)
            try:
                tok = kit.sign_jwt(payload, role)
                if isinstance(tok, str) and tok.count('.') == 2:
                    return tok
            except Exception:
                pass
            return enc({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + enc(payload) + '.sig'

    def dec(tok):
        p = tok.split('.')[1]
        p += '=' * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p))

    names = ('httpx', 'PRICES_PATH', 'RES_PATH', '_load', '_save')
    old = {n: g.get(n) for n in names}
    g['httpx'] = types.SimpleNamespace(get=fake_get)
    g['PRICES_PATH'] = 'P'
    g['RES_PATH'] = 'RES'
    g['_load'] = fake_load
    g['_save'] = fake_save
    k = K()
    try:
        r = run({'text': '라면 있어요?', 'context_id': 'c1', 'task_id': 't1'}, k)
        assert r.get('state') == 'input_required', r
        p = dec(r['data']['checkout_jwt'])
        assert p['item'] == 'G_RAMEN', p
        assert isinstance(p['task'], str) and p['task']
        assert type(p['price']) is int and p['price'] == 5200, p
        assert p['unit'] == 'R1' and p['currency'] == 'credits' and p['warranty_hours'] == 0
        assert p['claim'] == 'B' and p['iat'] == NOW and p['cert'] == 'cert-r1' and p['shop'] == K.name
        for bad in ('sku', 'iss', 'jti', 'exp'):
            assert bad not in p, p
        assert '정가 6,000 → 오늘 5,200' in r['reply'], r['reply']
        assert '실제 등급 B' in r['reply'] and '48시간' in r['reply'], r['reply']
        assert store['RES']['R1']['context'] == 'c1'

        r2 = run({'text': '40구 말고 좀 깎아 주세요', 'context_id': 'c1'}, k)
        p2 = dec(r2['data']['checkout_jwt'])
        assert p2['unit'] == 'R1' and 4500 <= p2['price'] < 5200 and p2['price'] == 5044, p2
        assert p2['task'] != p['task']

        r3 = run({'text': '1000원에 주세요', 'context_id': 'c1'}, k)
        p3 = dec(r3['data']['checkout_jwt'])
        assert 4500 <= p3['price'] < p2['price'] and type(p3['price']) is int, p3

        r4 = run({'text': '라면 주세요', 'context_id': 'c2'}, k)
        assert r4.get('defer') is True, r4

        r5 = run({'text': '휴지 있어요', 'context_id': 'c3'}, k)
        p5 = dec(r5['data']['checkout_jwt'])
        assert p5['unit'] == 'T1' and p5['item'] == 'G_TISSUE' and p5['price'] == 11000, p5
        assert '하자' in r5['reply'] and '실제 등급 C' in r5['reply'], r5['reply']

        r6 = run({'text': '두부 있나요', 'context_id': 'c4'}, k)
        assert r6.get('defer') is True, r6

        r7 = run({'text': '결제했는데 물건이 안 왔어요', 'context_id': 'c5'}, k)
        assert '주문번호' in r7['reply'] and 'tx' in r7['reply'] and 'checkout_jwt' not in (r7.get('data') or {}), r7
        r8 = run({'text': '환불요 tx 0x' + 'a' * 64, 'context_id': 'c5'}, k)
        assert r8.get('defer') is True

        po = g['parse_offer']
        assert po('40구 2개 주세요', 5000) is None
        assert po('4800원이면 살게요', 5000) == 4800
        assert po('500ml 짜리', 4000) is None

        assert k.roles and all(x == 'shop' for x in k.roles), k.roles
    finally:
        g.update(old)
