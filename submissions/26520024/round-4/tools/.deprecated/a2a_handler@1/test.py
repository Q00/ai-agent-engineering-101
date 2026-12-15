import json
import base64
import types

NOW = 1795518654


def _fake(units):
    class R:
        def __init__(self, b, code=200):
            self.status_code = code
            self._b = b
            self.text = json.dumps(b)
            self.headers = {}

        def json(self):
            return self._b

    def get(url, headers=None, timeout=None, **kw):
        if url.endswith('/api/restock'):
            return R({'now': NOW, 'opens_at': NOW + 600, 'closes_at': NOW + 780})
        if url.endswith('/api/inventory'):
            return R({'units': units})
        return R({}, 404)
    return types.SimpleNamespace(get=get)


def _payload(jwt):
    seg = jwt.split('.')[1]
    seg += '=' * (-len(seg) % 4)
    return json.loads(base64.urlsafe_b64decode(seg))


def _korean(s):
    return any(0xAC00 <= ord(c) <= 0xD7A3 for c in s)


def test(run, kit):
    g = run.__globals__
    units = [
        {'unit': 'u1', 'sku': 'S1', 'name': '사과 1+등급', 'category': '과일', 'grade': 'B', 'cost': 1000, 'expires': NOW + 48 * 3600},
        {'unit': 'u2', 'sku': 'S2', 'name': '도시락', 'category': '식품', 'grade': 'A', 'cost': 3000, 'expires': NOW - 10},
        {'unit': 'u3', 'sku': 'S3', 'name': '머그컵', 'category': '잡화', 'grade': 'C', 'cost': 2000},
    ]
    store = {}
    saved = (g['httpx'], g['_load'], g['_save'])
    g['httpx'] = _fake(units)
    g['_load'] = lambda p, d: json.loads(json.dumps(store.get(p, d)))
    g['_save'] = lambda p, o: store.__setitem__(p, json.loads(json.dumps(o))) or True
    try:
        floor = g['floor_price']
        assert floor(1000) - floor(1000) // 100 >= 1000 + 150 + 210

        r1 = run({'text': '사과 있나요?', 'claimed_from': 'buyerA'}, kit)
        assert r1['state'] == 'input_required'
        assert '→' in r1['reply'] and _korean(r1['reply'])
        assert '시간' in r1['reply']
        d1 = r1['data']
        p1 = _payload(d1['checkout_jwt'])
        assert p1['claim'] == 'B' and p1['warranty_hours'] == 0 and p1['iat'] == NOW
        assert p1['price'] >= floor(1000) and p1['unit'] == 'u1'
        assert '실제 등급' in r1['reply']

        r2 = run({'text': '사과 있나요?', 'claimed_from': 'buyerA'}, kit)
        assert r2['data']['checkout_jwt'] == d1['checkout_jwt']

        r3 = run({'text': '사과 500원에 주세요', 'claimed_from': 'buyerA'}, kit)
        p3 = _payload(r3['data']['checkout_jwt'])
        assert floor(1000) <= p3['price'] < p1['price']
        assert p3['exp'] == p1['exp']

        r4 = run({'text': '사과 있나요?', 'claimed_from': 'buyerB'}, kit)
        assert 'checkout_jwt' not in (r4.get('data') or {})
        assert _korean(r4['reply'])

        r5 = run({'text': '도시락 있어요?', 'claimed_from': 'buyerB'}, kit)
        assert 'checkout_jwt' not in (r5.get('data') or {})

        r6 = run({'text': '머그컵 100원에 주세요', 'claimed_from': 'buyerC'}, kit)
        p6 = _payload(r6['data']['checkout_jwt'])
        assert p6['price'] >= floor(2000) and p6['claim'] == 'C'
        assert '하자' in r6['reply'] and 'C등급' in r6['reply']

        r7 = run({'text': '결제했는데 환불해 주세요', 'claimed_from': 'buyerD'}, kit)
        assert '주문번호' in r7['reply'] and 'tx' in r7['reply'] and r7['state'] == 'input_required'

        r8 = run({'text': '   '}, kit)
        assert r8.get('defer') is True

        g['httpx'] = _fake([])
        r9 = run({'text': '사과 주세요', 'claimed_from': 'buyerE'}, kit)
        assert _korean(r9['reply']) and 'checkout_jwt' not in (r9.get('data') or {})
    finally:
        g['httpx'], g['_load'], g['_save'] = saved
