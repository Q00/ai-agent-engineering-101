def test(run, kit):
    g = run.__globals__
    me = kit.name
    ledger = [
        {'seq': 1, 'ts': 100, 'kind': 'supply', 'data': {'shop': me + ' ', 'units': ['u1', 'u2'], 'sku': 'G00000001'}},
        {'seq': 2, 'ts': 101, 'kind': 'supply', 'data': {'shop': '\ub9c8\ud2b8', 'units': ['x9']}},
        {'seq': 3, 'ts': 102, 'kind': 'settle', 'data': {'unit': 'u1', 'amount': 5000, 'sku': 'G00000001'}},
        {'seq': 3, 'ts': 102, 'kind': 'settle', 'data': {'unit': 'u1', 'amount': 5000, 'sku': 'G00000001'}},
        {'seq': 4, 'ts': 103, 'kind': 'settle', 'data': {'unit': 'u2', 'sku': 'G00000001'}},
        {'seq': 5, 'ts': 104, 'kind': 'settle', 'data': {'unit': 'x9', 'amount': 9000}},
    ]
    g['fetch_ledger'] = lambda k: ({'entries': ledger}, None)
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['our_units_count'] == 2, r
    assert r['sales_count'] == 1, r
    assert r['sales'][0]['net'] == 4740, r
    assert r['revenue_net'] == 4740 and r['revenue_gross'] == 5000
    assert r['skipped_no_price'] == 1
    assert r['oldest_ts'] == 100 and r['newest_ts'] == 104
    assert 'settle' in r['kinds_sample']
    g['fetch_ledger'] = lambda k: ([], None)
    r2 = run({}, kit)
    assert r2['ok'] is False and r2['warning'] == 'zero_units_found'
    assert r2['count'] == 0
    assert g['net_of'](5000) == 4740
