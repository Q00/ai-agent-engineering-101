def test(run, kit):
    g = run.__globals__
    NOW = 1795647912
    name = getattr(kit, 'name', 'me') or 'me'
    def fixture():
        es = [{'seq': 1, 'kind': 'supply', 'ts': NOW - 5000, 'data': {'shop': name, 'units': ['u1', 'u2']}},
              {'seq': 2, 'kind': 'supply', 'ts': NOW - 4900, 'data': {'shop': 'other', 'units': ['x1']}},
              {'seq': 3, 'kind': 'settle', 'ts': NOW - 300, 'data': {'sku': 'S1', 'unit': 'u1', 'amount': 2000}},
              {'seq': 4, 'kind': 'expire', 'ts': NOW - 200, 'data': {}},
              {'seq': 5, 'kind': 'settle', 'ts': NOW - 100, 'data': {'sku': 'S2', 'unit': 'x1', 'amount': 1500}},
              {'seq': 6, 'kind': 'settle', 'ts': NOW - 2, 'data': {'sku': 'S3', 'unit': 'zz', 'amount': 900}}]
        return es
    order = {'rev': False}
    def fake_get(url, params=None):
        if url.endswith('/api/restock'):
            return 200, {'now': NOW, 'open': False}, None
        es = fixture()
        if order['rev']:
            es = es[::-1]
        return 200, {'entries': es}, None
    g['http_get'] = fake_get
    r1 = run({}, kit)
    assert r1['ok'] is True, r1
    assert r1['newest_age_s'] < 10, r1
    assert r1['newest_seq'] == 6
    assert r1['market_settles_2h'] == 3, r1
    assert r1['kinds']['expire'] == 1 and r1['kinds']['supply'] == 2
    assert r1['our_unit_count'] == 2
    assert len(r1['our_settles']) == 1 and r1['our_settles'][0]['unit'] == 'u1'
    order['rev'] = True
    r2 = run({}, kit)
    assert r2 == r1, (r1, r2)
    def bad_get(url, params=None):
        return 500, None, None
    g['http_get'] = bad_get
    r3 = run({}, kit)
    assert r3['ok'] is False and 'error' in r3
