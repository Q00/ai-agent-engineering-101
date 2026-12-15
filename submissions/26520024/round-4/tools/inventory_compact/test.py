def test(run, kit):
    now = 1797255051
    body = {'now': now, 'balance': 5000, 'units': [
        {'sku': 'S1', 'id': 'u1', 'grade': 'A', 'expires_at': now + 7200, 'cost': 100},
        {'sku': 'S1', 'id': 'u2', 'grade': 'B', 'expires_at': now + 3600, 'cost': 90},
        {'sku': 'S2', 'id': 'u3', 'grade': 'C', 'expires_at': now - 60, 'cost': 50},
        {'sku': 'S2', 'id': 'u4', 'grade': 'A', 'expires_at': now + 36000},
        {'sku': 'S3', 'id': 'u5', 'grade': 'B', 'cost': 300},
    ]}
    g = run.__globals__
    g['load_inventory'] = lambda k: {'ok': True, 'body': body, 'date': None}
    g['load_restock_now'] = lambda k: (None, None)
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['dropped_expired'] == 1
    assert r['count'] == len(r['units']) == sum(v['n'] for v in r['by_sku'].values()) == 4
    assert not any('|u3|' in s for s in r['units'])
    for s in r['units']:
        assert len(s.split('|')) == 5
    goods = [s for s in r['units'] if '|u5|' in s][0]
    assert goods.split('|')[3] == 'null'
    assert r['units'][0].startswith('S1|u2|')
    g['load_inventory'] = lambda k: {'ok': False, 'error': 'HTTP 500'}
    r2 = run({}, kit)
    assert r2['ok'] is False and 'error' in r2
