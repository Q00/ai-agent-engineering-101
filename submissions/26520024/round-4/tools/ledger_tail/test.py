class R:
    def __init__(s, code, body, headers=None):
        s.status_code = code; s._b = body; s.headers = headers or {}
    def json(s):
        return s._b

def test(run, kit):
    g = run.__globals__
    NOW = 100000
    def page(after):
        a = int(after)
        if a < 0:
            a = 0
        rows = []
        for s in range(a + 1, min(a + 51, 201)):
            ts = NOW - 50000 + s * 250
            kind, data = 'note', {}
            if s == 3:
                kind, data = 'supply', {'shop': kit.name, 'units': ['U1']}
            if s == 195:
                kind, data = 'settle', {'unit': 'U1', 'item': 'G1', 'amount': 5000}
            if s == 196:
                kind, data = 'refused', {'unit': 'U1'}
            rows.append({'seq': s, 'kind': kind, 'ts': ts, 'data': data})
        return rows
    class H:
        @staticmethod
        def get(url, headers=None, timeout=None):
            if '/api/restock' in url:
                return R(200, {'now': NOW})
            if '/api/inventory' in url:
                return R(200, {'units': [{'unit': 'U9'}]})
            if '/api/ledger' in url:
                return R(200, {'entries': page(url.split('after=')[1])})
            return R(404, {})
    g['httpx'] = H
    r = run({}, kit)
    assert r['ok'], r
    assert r['newest_age_s'] <= 600, r
    assert any(s['unit'] == 'U1' for s in r['our_settles']), r
    assert len(r['entries_naming_us']) == 1, r
    assert r['our_unit_count'] == 2
    class E:
        @staticmethod
        def get(url, headers=None, timeout=None):
            raise RuntimeError('net down')
    g['httpx'] = E
    r = run({}, kit)
    assert r['ok'] is False and 'error' in r
