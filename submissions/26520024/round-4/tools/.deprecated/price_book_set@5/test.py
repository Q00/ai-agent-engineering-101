import json, math

def test(run, kit):
    g = run.__globals__
    NOW = 1795682660.0
    inv = {'units': [
        {'sku': 'Gfood5h', 'unit': 'u-5h', 'grade': 'A', 'cost': 9000, 'list_price': 20000, 'expires_at': NOW + 5*3600, 'category': '라면', 'name': '라면'},
        {'sku': 'Gfood5h', 'unit': 'u-exp', 'grade': 'A', 'list_price': 20000, 'expires_at': NOW - 60, 'category': '라면'},
        {'sku': 'Gkim', 'unit': 'u-a', 'grade': 'A', 'cost': 99999, 'list_price': 20000, 'expires_at': NOW + 100*3600, 'food': True, 'name': '김치'},
        {'sku': 'Gkim', 'unit': 'u-b', 'grade': 'B', 'cost': 1, 'list_price': 20000, 'expires_at': NOW + 30*3600, 'food': True, 'name': '김치', 'acquired_at': NOW - 30*3600},
        {'sku': 'Gkim', 'unit': 'u-c', 'grade': 'C', 'cost': 5000, 'list_price': 20000, 'expires_at': NOW + 100*3600, 'food': True},
        {'sku': 'Gtool', 'unit': 'u-g', 'grade': 'A', 'cost': 8000, 'list_price': 10000, 'category': '생활용품'},
        {'sku': 'Grice', 'unit': 'u-r', 'grade': 'B', 'cost': 30000, 'list_price': 40000, 'expires_at': NOW + 200*3600, 'food': True}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    r = run({'asks': {'Grice': {'B': 25000}}}, kit)
    assert r['ok'], r
    assert r['excluded_under_6h'] == 2
    p = json.load(open('prices.json', encoding='utf-8'))
    b = p['by_sku']
    assert 'Gfood5h' not in b
    a = b['Gkim']['u-a']
    assert a['ask'] == 15400 and a['floor'] == 154 + 510 and a['haggle_min'] == a['ask']
    ub = b['Gkim']['u-b']
    assert ub['ask'] == round(12800 * 0.97) and ub['haggle_min'] == round(ub['ask'] * 0.85)
    assert ub['floor'] == math.floor(ub['ask'] * 0.01) + 510
    uc = b['Gkim']['u-c']
    assert uc['ask'] == 10200 and uc['haggle_min'] == round(10200 * 0.85)
    assert b['Gtool']['u-g']['ask'] == round(10000 * 0.51 * 0.75)
    assert b['Gtool']['u-g']['haggle_min'] == b['Gtool']['u-g']['ask']
    assert b['Grice']['u-r']['ask'] == 25000 and b['Grice']['u-r']['haggle_min'] == 25000
    for us in b.values():
        for v in us.values():
            assert v['floor'] == math.floor(v['ask'] * 0.01) + 510
            assert isinstance(v['floor'], int) and isinstance(v['ask'], int)
            assert v['ask'] >= v['haggle_min'] >= v['floor']
            for k in ('ask', 'floor', 'haggle_min', 'grade', 'hours_left', 'name'):
                assert k in v
    assert p['floors']['Gkim'] == max(v['floor'] for v in b['Gkim'].values())
    assert p['Gkim']['units'] == 3
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
    assert p['version'] == 5
    test_ledger_and_noprice(run, kit, NOW)

def test_ledger_and_noprice(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gled', 'unit': 'u-l', 'grade': 'B', 'list_price': 20000, 'food': True, 'expires_at': NOW + 100*3600},
        {'sku': 'Gnone', 'unit': 'u-n', 'grade': 'A', 'cost': 0, 'category': '생활용품'}]}
    led = [{'kind': 'settle', 'ts': NOW - 100, 'data': {'sku': 'Gled', 'amount': 9000, 'claim': 'B'}},
           {'kind': 'settle', 'ts': NOW - 200, 'data': {'sku': 'Gled', 'amount': 11000, 'cert': {'grade': 'B'}}},
           {'kind': 'settle', 'ts': NOW - 90000, 'data': {'sku': 'Gled', 'amount': 99999, 'grade': 'B'}}]
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    r = run({}, kit)
    assert r['ok'], r
    assert 'Gnone' in r['skus_no_price']
    p = json.load(open('prices.json', encoding='utf-8'))
    assert 'Gnone' not in p['by_sku']
    v = p['by_sku']['Gled']['u-l']
    assert v['ask'] == 10000 and v['source'] == 'ledger'
    assert v['floor'] < v['ask'] and v['floor'] == math.floor(v['ask'] * 0.01) + 510
