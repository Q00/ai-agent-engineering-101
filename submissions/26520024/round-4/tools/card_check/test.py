def test(run, kit):
    g = run.__globals__
    calls = []

    class Resp:
        def __init__(self, code, data):
            self.status_code = code
            self._d = data
            self.text = str(data)
        def json(self):
            return self._d

    class FakeHttpx:
        def __init__(self, resp):
            self.resp = resp
        def get(self, url, **kw):
            calls.append(url)
            assert 'trycloudflare' not in url
            if isinstance(self.resp, Exception):
                raise self.resp
            return self.resp
        def post(self, url, **kw):
            calls.append(url)
            raise AssertionError('no POST expected')

    body = {'shops': [
        {'name': 'other', 'stock': [{'sku': 'G00000001', 'unit': 'x'}]},
        {'name': kit.name, 'stock': [{'sku': 'G81ed2825', 'unit': 'u1'}, {'sku': 'G81ed2825', 'unit': 'u2'}, {'sku': 'G11111111', 'unit': 'u3'}],
         'reviews': [{'stars': 5, 'text': 'good', 'ts': 1}, {'stars': 4, 'text': 'ok', 'ts': 3}, {'stars': 3, 'text': 'meh', 'ts': 2}]}]}
    g['httpx'] = FakeHttpx(Resp(200, body))
    r = run({}, kit)
    assert r['listed'] is True and r['stock'] == 3 and r['ok'] is True, r
    assert r['stock_by_sku']['G81ed2825'] == 2
    assert len(r['reviews']) == 2 and r['reviews'][0]['ts'] == 3
    assert isinstance(r['shop_url_host'], str)

    g['httpx'] = FakeHttpx(Resp(200, {'shops': [{'name': 'other', 'stock': []}]}))
    r = run({}, kit)
    assert r['listed'] is False and r['ok'] is False and r['stock'] == 0

    g['httpx'] = FakeHttpx(Resp(200, [{'name': kit.name, 'stock': []}]))
    r = run({}, kit)
    assert r['listed'] is True and r['stock'] == 0 and r['ok'] is False

    g['httpx'] = FakeHttpx(Resp(503, 'down'))
    r = run({}, kit)
    assert r['ok'] is False and 'error' in r

    g['httpx'] = FakeHttpx(RuntimeError('boom'))
    r = run({}, kit)
    assert r['ok'] is False and 'network' in r['error']

    assert calls and all('trycloudflare' not in u for u in calls)
    assert all(u.endswith('/api/shops') for u in calls)
