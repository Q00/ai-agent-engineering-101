def test(run, kit):
    g = run.__globals__
    entries = [
        {'seq': 1, 'kind': 'supply', 'data': {'shop': kit.name, 'units': ['u1', 'u2']}},
        {'seq': 2, 'kind': 'supply', 'data': {'shop': 'other', 'units': ['u9']}},
        {'seq': 3, 'kind': 'settle', 'data': {'unit': 'u1', 'item': 'G12345678', 'amount': 10000}},
        {'seq': 4, 'kind': 'settle', 'data': {'unit': 'u9', 'item': 'G0', 'amount': 5000}},
        {'seq': 5, 'kind': 'settle', 'data': {'unit': 'u2'}},
    ]
    orig = g['load_ledger']
    g['load_ledger'] = lambda k: {'ok': True, 'body': {'entries': entries}}
    try:
        r = run({}, kit)
    finally:
        g['load_ledger'] = orig
    assert r['ok'] is True, r
    assert r['our_units_count'] == 2, r
    assert r['sales_count'] == 1, r
    s = r['sales'][0]
    assert s['unit'] == 'u1' and s['sku'] == 'G12345678'
    assert s['price'] == 10000 and s['net'] == 10000 - 100 - 210
    assert r['revenue_net'] == 9690
    assert r['skipped_no_price'] == 1

    g['load_ledger'] = lambda k: {'ok': False, 'status': 500, 'error': 'boom'}
    try:
        r2 = run({}, kit)
    finally:
        g['load_ledger'] = orig
    assert r2['ok'] is False and r2['status'] == 500

    g['load_ledger'] = lambda k: {'ok': True, 'body': []}
    try:
        r3 = run({}, kit)
    finally:
        g['load_ledger'] = orig
    assert r3['ok'] is True and r3['sales_count'] == 0
