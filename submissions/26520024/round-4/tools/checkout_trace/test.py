import json, base64
from urllib.parse import urlparse


def _b64(o):
    return base64.urlsafe_b64encode(json.dumps(o, ensure_ascii=False).encode()).decode().rstrip('=')


def _jwt(p):
    return _b64({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b64(p) + '.sig'


class _R:
    def __init__(self, code, body):
        self.status_code = code
        self._b = body
        self.headers = {}

    def json(self):
        return self._b


NOW = 1795633313


class _FakeHttpx:
    @staticmethod
    def get(url, headers=None, timeout=None):
        if '/api/restock' in url:
            return _R(200, {'now': NOW})
        if '/api/inventory' in url:
            return _R(200, {'units': [{'unit': 'u-good'}, {'unit': 'u-bad'}]})
        if '/api/ledger' in url:
            return _R(200, {'entries': [{'seq': 7, 'kind': 'settle', 'data': {'unit': 'u-other'}}]})
        return _R(404, {})


class _Kit:
    market = 'https://market.example'
    name = 'shopname'
    shop_url = 'https://abc.trycloudflare.com'
    testing = True

    def token(self, role):
        return 't'


def test(run, kit):
    k = _Kit()
    try:
        k.name = kit.name
        k.shop_url = kit.shop_url or k.shop_url
    except Exception:
        pass
    good = {'item': 'G0123abcd', 'price': 1500, 'unit': 'u-good', 'task': 'co-1', 'currency': 'credits', 'shop': k.name, 'shop_url': k.shop_url, 'iat': NOW - 60, 'expires': NOW + 600}
    bad = {'item': '취나물', 'price': 1500, 'unit': 'u-bad', 'currency': 'credits', 'shop': k.name, 'shop_url': k.shop_url, 'iat': NOW - 60, 'expires': NOW + 600}
    recs = [{'id': 'co-good', 'checkout_jwt': _jwt(good), 'market_now': NOW - 60}, {'id': 'co-bad', 'checkout_jwt': _jwt(bad)}]
    g = run.__globals__
    g['httpx'] = _FakeHttpx
    g['load_checkouts'] = lambda: recs
    g['load_reservations'] = lambda: {}
    out = run({}, k)
    json.dumps(out)
    assert out['ok'] is True, out
    assert out['total'] == 2, out
    by = {it['id']: it for it in out['items']}
    assert by['co-good']['flags'] == [], by['co-good']
    fb = by['co-bad']['flags']
    assert 'item_not_sku' in fb and 'task_missing' in fb, fb
    assert out['unsettled_by_reason'].get('item_not_sku') == 1
    g['load_checkouts'] = lambda: None
    g['load_reservations'] = lambda: None
    out2 = run({}, k)
    assert out2['total'] == 0 and isinstance(out2['items'], list)
