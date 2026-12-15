def test(run, kit):
    g = run.__globals__
    now = 1796887406
    name = kit.name
    rows = [
        {'seq': 1, 'kind': 'supply', 'ts': now - 30000, 'data': {'shop': name, 'sku': 'S1', 'qty': 2, 'total': 20000, 'units': ['u1', 'u2']}},
        {'seq': 2, 'kind': 'supply', 'ts': now - 3600, 'data': {'shop': 'other', 'sku': 'S1', 'qty': 3, 'total': 30000, 'units': [{'id': 'x1', 'grade': 'A'}, {'id': 'x2', 'grade': 'B'}, 'x3']}},
        {'seq': 3, 'kind': 'settle', 'ts': now - 20000, 'data': {'sku': 'S1', 'unit': 'u1', 'amount': 15000}},
        {'seq': 4, 'kind': 'settle', 'ts': now - 600, 'data': {'sku': 'S1', 'unit': 'x1', 'amount': 18000}},
        {'seq': 5, 'kind': 'settle', 'ts': now, 'data': {'sku': 'S1', 'unit': 'x2', 'amount': 16000}},
    ]
    g['load_ledger'] = lambda m: (rows, 1, None)
    g['load_supply_prices'] = lambda m: ({'S1': {'price': 9000}}, None)
    g['load_catalog'] = lambda m: ([{'sku': 'S1', 'name': '쌀', 'list_price': 20000}], None)
    r = run({'skus': ['S1', 'S9']}, kit)
    assert r['ok'] and r['now'] == now and r['rows_read'] == 5, r
    s = r['skus']['S1']
    assert s['name'] == '쌀' and s['list_price'] == 20000
    assert s['market_4h']['supply_units'] == 3
    assert s['market_4h']['sales'] == 2 and s['market_4h']['median_paid'] == 17000
    assert s['market_4h']['median_paid_prev_4h'] == 15000
    assert s['market_4h']['by_grade']['A'] == {'sales': 1, 'median_paid': 18000}
    assert s['market_24h']['sales'] == 3 and s['market_24h']['median_paid'] == 16000
    assert s['ours_24h']['sales'] == 1 and s['ours_24h']['amounts'] == [15000]
    assert s['our_costs'] == [10000.0, 10000.0] and s['our_cost_median'] == 10000
    assert s['on_shelf'] == 1 and s['supply_price_now'] == 9000
    assert s['left_per_unit']['at_our_median'] is None
    assert s['left_per_unit']['at_market_4h_median'] == 17000 - 170 - 210 - 10000
    e = r['skus']['S9']
    assert e['our_costs'] == [] and e['market_4h']['sales'] == 0 and e['left_per_unit']['at_market_4h_median'] is None
    g['load_ledger'] = lambda m: ([], 1, 'HTTP 500')
    r2 = run({'skus': ['S1']}, kit)
    assert r2['ok'] is False and 'error' in r2
    assert run({}, kit)['ok'] is False
