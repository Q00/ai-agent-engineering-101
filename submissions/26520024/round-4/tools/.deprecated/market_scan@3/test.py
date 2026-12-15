import json

def test(run, kit):
    me = kit.name
    led = {'now': 10000, 'entries': [
        {'seq': 1, 'ts': 9000, 'kind': 'supply', 'round': 4, 'data': {'shop': me, 'units': ['u1', 'u2']}},
        {'seq': 2, 'ts': 9000, 'kind': 'supply', 'round': 4, 'data': {'shop': 'other', 'units': ['x1']}},
        {'seq': 3, 'ts': 9500, 'kind': 'settle', 'round': 4, 'data': {'unit': 'u1', 'sku': 'G00000001', 'name': '라면', 'amount': 20000, 'grade': 'A', 'shop': 'https://old-tunnel.example'}},
        {'seq': 4, 'ts': 9600, 'kind': 'settle', 'round': 4, 'data': {'unit': 'x1', 'sku': 'G00000001', 'name': '라면', 'amount': 18000, 'shop': 'https://other.example'}},
        {'seq': 5, 'ts': 9700, 'kind': 'broken', 'round': 4, 'data': {}},
        {'seq': 6, 'ts': 9800, 'kind': 'broken', 'round': 4, 'data': {}}]}
    shops = {'shops': [{'name': me, 'stock': {'G00000001': 2, 'G00000002': 1}}, {'name': 'a', 'stock': {'G00000001': 1}}, {'name': 'b', 'stock': [{'sku': 'G00000001', 'qty': 3}]}]}
    sp = {'prices': [{'sku': 'G00000002', 'name': '우유', 'surge': True, 'factor': 1.5}, {'sku': 'G00000001', 'factor': 1.0}]}
    fake = {'restock': {'now': 10000, 'open': False}, 'village': {'day': 3}, 'ledger': led, 'supply_prices': sp, 'shops': shops, 'demand': {'categories': ['식품']}}
    run.__globals__['load_all'] = lambda base: json.loads(json.dumps(fake))
    r = run({}, kit)
    json.dumps(r)
    assert r['ok'] is True
    assert r['our_units_in_ledger'] == 2
    assert r['our_sales']['count'] == 1, r['our_sales']
    assert r['our_sales']['revenue'] == 20000
    assert r['our_sales']['by_sku']['G00000001']['units'] == 1
    assert r['top_sold'] and r['top_sold'][0]['units'] == 2 and r['top_sold'][0]['shops'] == 2
    assert r['settle_count'] == 2 and r['median_amount'] == 19000
    assert r['broken_count'] == 2
    assert [s['sku'] for s in r['surge']] == ['G00000002']
    assert r['demand'] == ['식품']
    assert r['shop_count'] == 3
    assert [h['sku'] for h in r['herd']] == ['G00000001']
    assert r['our_skus_in_herd'] == ['G00000001']
    assert r['our_skus_in_surge'] == ['G00000002']
    fake2 = dict(fake, ledger={'_error': 'HTTP 500'})
    run.__globals__['load_all'] = lambda base: json.loads(json.dumps(fake2))
    r2 = run({}, kit)
    assert r2['ok'] is False and 'ledger' in r2['errors'] and r2['top_sold'] == []
