class FakeResp:
    def __init__(self, status, body, date='Thu, 03 Dec 2026 06:51:48 GMT'):
        self.status_code = status
        self._b = body
        self.headers = {'date': date}
        self.text = str(body)
    def json(self):
        if isinstance(self._b, Exception):
            raise self._b
        return self._b


def make_httpx(routes):
    class Client:
        def __init__(self, *a, **k):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, url, **k):
            for key, val in routes.items():
                if url.endswith(key):
                    if isinstance(val, Exception):
                        raise val
                    return val
            raise RuntimeError('unrouted ' + url)
    class M:
        pass
    m = M()
    m.Client = Client
    return m


VILLAGE = {'day': 4, 'part': 'afternoon', 'weather': 'rain', 'market_day': True, 'payday': False, 'households': 120, 'in_town': 37}


def test(run, kit):
    g = run.__globals__
    orig = g['httpx']
    try:
        # closed window, now from restock
        g['httpx'] = make_httpx({'/api/village': FakeResp(200, VILLAGE),
                                 '/api/restock': FakeResp(200, {'now': 1796280708, 'open': False, 'opens_at': 1796281008, 'closes_at': 1796281608})})
        r = run({}, kit)
        assert r['ok'] is True, r
        assert r['now'] == 1796280708 and r['now_source'] == 'restock'
        assert r['village']['in_town'] == 37 and r['village']['weather'] == 'rain'
        assert set(r['village']) == {'day', 'part', 'weather', 'market_day', 'payday', 'households', 'in_town'}
        assert r['restock']['open'] is False
        assert r['restock']['seconds_to_open'] == 300
        # open window -> 0
        g['httpx'] = make_httpx({'/api/village': FakeResp(200, VILLAGE),
                                 '/api/restock': FakeResp(200, {'now': 1796280708, 'open': True, 'opens_at': 1796280000, 'closes_at': 1796281000})})
        r = run({}, kit)
        assert r['restock']['seconds_to_open'] == 0 and r['restock']['open'] is True
        # restock without now -> Date header (06:51:48Z = 1796280708), next_open
        g['httpx'] = make_httpx({'/api/village': FakeResp(200, VILLAGE),
                                 '/api/restock': FakeResp(200, {'open': False, 'next_open': 1796280808, 'closes_at': 1796281408})})
        r = run({}, kit)
        assert r['now_source'] == 'date_header' and r['now'] == 1796280708, r
        assert r['restock']['seconds_to_open'] == 100
        # error path: village 500, restock fine
        g['httpx'] = make_httpx({'/api/village': FakeResp(500, {'error': 'x'}),
                                 '/api/restock': FakeResp(200, {'now': 1796280708, 'open': False, 'opens_at': 1796280768, 'closes_at': 1796281000})})
        r = run({}, kit)
        assert r['ok'] is False and 'error' in r
        assert r['village'] is None and r['restock']['seconds_to_open'] == 60
        # network error on restock, village fine
        g['httpx'] = make_httpx({'/api/village': FakeResp(200, VILLAGE),
                                 '/api/restock': RuntimeError('boom')})
        r = run({}, kit)
        assert r['ok'] is False and r['restock'] is None
        assert r['village']['day'] == 4 and r['now'] == 1796280708
    finally:
        g['httpx'] = orig
