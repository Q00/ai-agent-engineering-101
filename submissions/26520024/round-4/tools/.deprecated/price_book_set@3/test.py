import json

def test(run, kit):
    g = run.__globals__
    NOW = 1795587276.0
    inv = {'units': [
        {'sku': 'G09f9e9c3', 'unit': 'u-clr', 'grade': 'C', 'cost': 13792, 'list_price': 22900, 'expires_at': NOW + 2*3600, 'category': '라면'},
        {'sku': 'G09f9e9c3', 'unit': 'u-old', 'grade': 'C', 'cost': 12000, 'list_price': 22900, 'expires_at': NOW + 1800, 'category': '라면'},
        {'sku': 'G0011e806', 'unit': 'u2', 'grade': 'B', 'cost': 9995, 'list_price': 23230, 'expires_at': NOW + 50*3600, 'food': True},
        {'sku': 'G0011e806', 'unit': 'u3', 'grade': 'B', 'cost': 16590, 'list_price': 23230, 'expires_at': NOW + 72*3600, 'food': True},
        {'sku': 'Gtool0001', 'unit': 'ug', 'grade': 'C', 'cost': 5000, 'list_price': 9000, 'expires_at': NOW + 2*3600, 'category': '주방용품'},
        {'sku': 'Gtool0002', 'unit': 'ue', 'grade': 'A', 'list_price': 10000, 'category': '생활용품'}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    r = run({'asks': {'G0011e806': 15900}}, kit)
    assert r['ok'], r
    assert r['skus_with_null_floor'] == []
    p = json.load(open('prices.json', encoding='utf-8'))
    b = p['by_sku']
    assert 'u-old' not in b['G09f9e9c3']
    assert b['G09f9e9c3']['u-clr']['ask'] == 14144 and b['G09f9e9c3']['u-clr']['clearance']
    f2, f3 = b['G0011e806']['u2']['floor'], b['G0011e806']['u3']['floor']
    assert f2 != f3 and f2 >= 9995 + 210 + 1500
    assert p['floors']['G0011e806'] == max(f2, f3)
    assert p['asks']['G0011e806'] >= p['floors']['G0011e806']
    assert p['G0011e806']['floor'] == max(f2, f3)
    gu = b['Gtool0001']['ug']
    assert gu['clearance'] is False and gu['floor'] >= 5000 + 210 + 750
    assert b['Gtool0002']['ue']['cost_estimated'] and b['Gtool0002']['ue']['cost'] == 7500
    for us in b.values():
        for v in us.values():
            assert isinstance(v['floor'], int) and v['ask'] >= v['floor']
    assert len(json.dumps(r)) < 1800
