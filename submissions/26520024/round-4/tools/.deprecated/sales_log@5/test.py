import json


class K:
    market = 'https://m.test'
    name = 'ourshop'
    testing = True
    def address(self, role):
        return '0xabc'


def make_fetch(now, entries, fail_from=None):
    def fake(base, path):
        if path == '/api/restock':
            return 200, {'now': now}, None
        if path == '/api/shops':
            return 200, [{'id': 's1', 'name': 'ourshop', 'wallet': '0xABC'}], None
        if path.startswith('/api/ledger'):
            n = int(path.split('after=-')[1])
            i = n // 2000
            if fail_from and i >= fail_from:
                return 500, {'error': 'boom'}, None
            k = min(len(entries), i * 3)
            return 200, {'entries': entries[-k:]}, None
        return 404, None, None
    return fake


def test(run, kit):
    g = run.__globals__
    g['write_file'] = lambda p, o: True
    now = 1795611055
    H = 3600
    ents = [
        {'seq': 1, 'ts': now - 50 * H, 'kind': 'supply', 'data': {'shop': 'other', 'units': ['x1']}},
        {'seq': 2, 'ts': now - 7 * H, 'kind': 'supply', 'data': {'shop': 'ourshop', 'units': ['u1', 'u2']}},
        {'seq': 3, 'ts': now - 6.5 * H, 'kind': 'settle', 'data': {'unit': 'u2', 'amount': 9000, 'sku': 'Gaa'}},
        {'seq': 4, 'ts': now - 2 * H, 'kind': 'settle', 'data': {'unit': 'x1', 'amount': 5000, 'sku': 'Gbb'}},
        {'seq': 5, 'ts': now - 1 * H, 'kind': 'settle', 'data': {'unit': 'u1', 'amount': 3838, 'sku': 'Gaa'}},
        {'seq': 6, 'ts': now - 60, 'kind': 'note', 'data': {}},
    ]
    g['fetch_json'] = make_fetch(now, ents)
    r = run({}, K())
    assert r['ok'], r
    assert abs(r['window_to'] - r['now']) <= 900
    units = [s['unit'] for s in r['sales']]
    assert units == ['u1'], r
    assert r['revenue_net'] == 3838 - 38 - 210
    assert 'supply_history_truncated' not in r['warnings'], r
    assert 'window_stale' not in r['warnings']
    json.dumps(r)
    # second page fails: error reported, truncation flagged, 7 h supply still unseen only if not read
    g['fetch_json'] = make_fetch(now, ents, fail_from=2)
    r2 = run({}, K())
    assert r2['ok'], r2
    assert any(w.startswith('page_error') for w in r2['warnings']), r2
    assert 'supply_history_truncated' in r2['warnings'], r2
    assert all(s['unit'] != 'x1' for s in r2['sales'])
    # first page fails -> ok false
    g['fetch_json'] = make_fetch(now, ents, fail_from=1)
    r3 = run({}, K())
    assert r3['ok'] is False and 'error' in r3
