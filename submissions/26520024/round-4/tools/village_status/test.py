import os

KEYS = ['ok', 'now', 'day', 'part', 'weather', 'market_day', 'payday', 'households', 'in_town',
        'wanting_to_come', 'restock_open', 'opens_at', 'closes_at', 'seconds_to_open']


class Resp:
    def __init__(self, code, body, date='Wed, 02 Dec 2026 14:00:00 GMT'):
        self.status_code = code
        self._b = body
        self.headers = {'date': date}
        self.text = str(body)

    def json(self):
        return self._b


class FakeHttpx:
    def __init__(self, routes):
        self.routes = routes

    def get(self, url, **kw):
        for k, v in self.routes.items():
            if url.endswith(k):
                if isinstance(v, Exception):
                    raise v
                return v
        raise RuntimeError('no route')


def snapshot():
    out = []
    for root, dirs, files in os.walk('.'):
        for f in files:
            p = os.path.join(root, f)
            try:
                out.append((p, os.path.getmtime(p)))
            except OSError:
                pass
    return sorted(out)


def test(run, kit):
    g = run.__globals__
    real = g['httpx']
    before = snapshot()
    try:
        # 1) shape, and seconds_to_open from market now (1000 s, far from local clock)
        g['httpx'] = FakeHttpx({
            '/api/village': Resp(200, {'day': 5, 'part': 'evening', 'weather': 'rain', 'market_day': True,
                                       'payday': False, 'households': 40, 'in_town': 12, 'wanting_to_come': 7}),
            '/api/restock': Resp(200, {'now': 1000000000, 'open': False, 'opens_at': 1000001000,
                                       'closes_at': 1000001600}),
        })
        r = run({}, kit)
        assert isinstance(r, dict)
        for k in KEYS:
            assert k in r, k
        assert r['ok'] is True
        assert r['seconds_to_open'] == 1000, r
        assert r['restock_open'] is False
        assert r['day'] == 5 and r['wanting_to_come'] == 7

        # ISO times plus Date header fallback when restock lacks now
        g['httpx'] = FakeHttpx({
            '/api/village': Resp(500, {}),
            '/api/restock': Resp(200, {'open': False, 'opens_at': '2026-12-02T14:05:00Z'}),
        })
        r = run({}, kit)
        assert r['ok'] is True and r['now_source'] == 'date_header'
        assert r['seconds_to_open'] == 300, r
        assert r['day'] is None and r['errors']

        # 3) errors never raise
        g['httpx'] = FakeHttpx({'/api/village': RuntimeError('down'), '/api/restock': RuntimeError('down')})
        r = run({}, kit)
        assert r['ok'] is False and 'error' in r
        for k in KEYS:
            assert k in r
        g['httpx'] = FakeHttpx({'/api/village': Resp(200, ['x']), '/api/restock': Resp(404, None)})
        r = run({}, kit)
        assert r['ok'] is False
    finally:
        g['httpx'] = real
    # 4) nothing written
    assert snapshot() == before
