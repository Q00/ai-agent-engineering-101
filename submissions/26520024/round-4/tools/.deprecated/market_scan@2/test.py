import json as _json


class _Resp:
    def __init__(self, body, status=200):
        self.status_code = status
        self._b = body

    def json(self):
        return self._b


BODIES = {
    '/api/restock': {'now': 1000, 'next_open': 2000, 'closes_at': 2180, 'open': False},
    '/api/village': {'day': 3, 'part': 'evening', 'weather': 'rain', 'market_day': False, 'payday': True, 'in_town': 12},
    '/api/ledger?after=-300': {'entries': [
        {'seq': 1, 'kind': 'settle', 'sku': 'GX', 'amount': 100, 'shop': 'me'},
        {'seq': 2, 'kind': 'settle', 'sku': 'GX', 'amount': 200, 'shop': 'other'},
        {'seq': 3, 'kind': 'supply', 'sku': 'GY', 'amount': 50, 'shop': 'me'},
        {'seq': 4, 'kind': 'broken', 'sku': 'GY'}]},
    '/api/supply-prices': {'surge': ['GZ'], 'items': [
        {'sku': 'GX', 'name': 'X라면', 'price': 10},
        {'sku': 'GY', 'name': 'Y', 'surging': True}]},
    '/api/shops': {'shops': [
        {'id': 'me', 'stock': {'GX': 2, 'GY': 1}},
        {'id': 'a', 'stock': {'GX': 1}},
        {'id': 'b', 'stock': [{'sku': 'GX', 'qty': 3}, {'sku': 'GY', 'qty': 0}]}]},
    '/api/demand': {'categories': [{'category': 'c%d' % i} for i in range(14)]},
    '/api/inventory': {'shop': {'id': 'me'}, 'units': [{'sku': 'GZ'}]},
}


class _Client:
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, headers=None):
        path = url.split('example.test', 1)[1]
        if path not in BODIES:
            return _Resp(None, 404)
        return _Resp(BODIES[path])


class _FakeHttpx:
    Client = _Client


class _Kit:
    market = 'https://example.test'
    name = 'shopname'
    testing = True

    def token(self, role):
        return 'tok'


def test(run, kit):
    g = run.__globals__
    old = g['httpx']
    g['httpx'] = _FakeHttpx
    try:
        r = run({}, _Kit())
    finally:
        g['httpx'] = old
    _json.dumps(r)
    assert r['ok'] is True, r
    assert r['settle_count'] == 2, r
    assert r['broken_count'] == 1, r
    assert len(r['settles_sample']) == 2 and r['settles_sample'][0]['amount'] == 200, r
    assert [s['amount'] for s in r['own_settles']] == [100], r
    top = r['top_sold'][0]
    assert top['sku'] == 'GX' and top['count'] == 2 and top['avg_price'] == 150, top
    assert sorted(top['shops']) == ['me', 'other'], top
    herd = {h['sku']: h for h in r['herd']}
    assert 'GX' in herd and herd['GX']['shops'] == 3 and herd['GX']['name'] == 'X라면', r['herd']
    assert 'GY' not in herd
    assert r['our_skus_in_herd'] == ['GX'], r
    assert sorted(r['surge']) == ['GY', 'GZ'], r['surge']
    assert r['our_skus_in_surge'] == ['GY', 'GZ'], r['our_skus_in_surge']
    assert len(r['demand']) == 10
    assert r['restock']['now'] == 1000 and r['restock']['open'] is False
    assert r['village']['in_town'] == 12
    assert r['raw_keys']['ledger'] == ['entries'] and r['raw_keys']['shops'] == ['shops']
    assert 'tok' not in _json.dumps(r)
    assert r['errors'] == [], r['errors']
