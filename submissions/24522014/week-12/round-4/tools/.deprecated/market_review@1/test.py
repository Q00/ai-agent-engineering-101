def test(run, kit):
    now = 1795590901
    rows = [
        {'seq': 1, 'ts': now - 100, 'type': 'settle', 'data': {'sku': 'A', 'amount': 10000, 'unit': 'u1', 'shop': 'x'}},
        {'seq': 2, 'ts': now - 200, 'type': 'settle', 'data': {'sku': 'A', 'amount': 10000, 'unit': 'u2', 'sealed': True}},
        {'seq': 3, 'ts': now - 300, 'type': 'settle', 'data': {'sku': 'A', 'amount': 10000, 'unit': 'u3'}},
        {'seq': 4, 'ts': now - 8 * 3600, 'type': 'settle', 'data': {'sku': 'A', 'amount': 99999, 'unit': 'u4'}},
        {'seq': 5, 'ts': now - 400, 'type': 'supply', 'data': {'shop': kit.name, 'sku': 'A', 'qty': 2, 'total': 8000, 'units': ['u1', 'u3']}},
    ]
    catalog = [{'sku': 'A', 'name': '테스트', 'kind': 'food'}]
    inv = {'units': [{'sku': 'A', 'cost': 4000}]}
    out = run({'fixture': {'rows': rows, 'catalog': catalog, 'inv': inv}}, kit)
    top = out['plan_top12'][0]
    assert top['sku'] == 'A' and top['n'] == 2 and top['max_unit_cost'] == 8809
    assert out['our_sales6'] == 2 and out['our_sales1'] == 2
    assert out['cover'] == 1.0
    return True
