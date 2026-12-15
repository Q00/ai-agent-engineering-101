class _R:
    def __init__(self, body, status=200):
        self.status_code = status
        self._b = body
        self.text = ''
        self.headers = {'date': 'Wed, 25 Nov 2026 10:39:29 GMT'}
    def json(self):
        return self._b


def test(run, kit):
    g = run.__globals__
    NOW = 1795603169
    me = kit.name or 'me'
    p1 = [{'seq': 1, 'ts': NOW - 900, 'kind': 'supply', 'data': {'shop': me, 'units': ['u1', 'u2']}},
          {'seq': 2, 'ts': NOW - 800, 'kind': 'settle', 'data': {'item': 'G0000aaaa', 'unit': 'u1', 'amount': '10000'}}]
    p2 = [{'seq': 3, 'ts': NOW - 100, 'kind': 'settle', 'data': {'item': 'G0000aaaa', 'unit': 'u2', 'price': 5000.4}},
          {'seq': 4, 'ts': NOW - 50, 'kind': 'settle', 'data': {'item': 'G0000aaaa', 'unit': 'u2'}},
          {'seq': 5, 'ts': NOW - 20, 'kind': 'settle', 'data': {'item': 'Gx', 'unit': 'other', 'amount': 9}}]

    class FakeHttpx:
        @staticmethod
        def get(url, params=None, timeout=None):
            assert 'trycloudflare' not in url
            if url.endswith('/api/shops'):
                return _R([{'name': me, 'id': 'shop-1'}])
            if params and params.get('after') == -2000:
                return _R({'now': NOW, 'latest': 5, 'entries': p1})
            return _R({'now': NOW, 'latest': 5, 'entries': p2})
    g['httpx'] = FakeHttpx
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['last_seq'] == 5 and r['pages'] == 2
    assert NOW - r['last_ts'] <= 600
    assert 'window_stale' not in r['warnings']
    assert r['our_units_count'] > 0
    assert r['sales_count'] == 2 and r['skipped_no_price'] == 1
    assert r['revenue_gross'] == 15000
    assert r['revenue_net'] == (10000 - 100 - 210) + (5000 - 50 - 210)
    assert r['by_sku']['G0000aaaa']['n'] == 2
    assert r['last'][0]['seq'] == 3 and isinstance(r['last'][0]['amount'], int)
    assert len(str(r)) < 1800

    class Bad:
        @staticmethod
        def get(url, params=None, timeout=None):
            return _R({}, 503)
    g['httpx'] = Bad
    r2 = run({}, kit)
    assert r2['ok'] is False and r2['status'] == 503
