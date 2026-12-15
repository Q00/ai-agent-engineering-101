def test(run, kit):
    now = 1795590901
    me = 'kcwarni-mart'
    url = 'https://die-assists-strategies-ver.trycloudflare.com'
    catalog = [{'sku': 'Gab7c8b3d', 'name': '계란', 'kind': 'food'}, {'sku': 'G02f9f99c', 'name': '총각김치', 'kind': 'food'}, {'sku': 'G00327e80', 'name': '소파', 'kind': 'goods'}]
    rows = [
        {'seq': 1, 'ts': now - 50, 'type': 'join', 'data': {'name': me, 'url': url + '/'}},
        {'seq': 2, 'ts': now - 100, 'type': 'settle', 'data': {'sku': 'Gab7c8b3d', 'amount': 8000, 'unit': 'u1', 'shop': url}},
        {'seq': 3, 'ts': now - 120, 'type': 'settle', 'data': {'sku': 'Gab7c8b3d', 'amount': 9000, 'unit': 'u2', 'shop': 'https://other.example/'}},
        {'seq': 4, 'ts': now - 130, 'type': 'settle', 'data': {'sku': 'G02f9f99c', 'amount': 9000, 'unit': 'u3', 'shop': 'https://other.example/'}},
        {'seq': 5, 'ts': now - 140, 'type': 'settle', 'data': {'sku': 'G02f9f99c', 'amount': 9000, 'unit': 'u4', 'sealed': True, 'shop': url + '/'}},
        {'seq': 6, 'ts': now - 150, 'type': 'supply', 'data': {'sku': 'Gab7c8b3d', 'qty': 10, 'total': 50000, 'shop': me, 'units': ['u1']}},
    ]
    inv = {'units': [{'sku': 'Gab7c8b3d', 'cost': 10000}, {'sku': 'G00327e80', 'cost': 1000000}]}
    demand = [{'time': now - 60, 'sku': 'Gab7c8b3d', 'text': '계란'}, {'time': now - 70, 'sku': None, 'text': '없는'}, {'time': now - 100000, 'sku': 'G02f9f99c', 'text': 'x'}]
    out = run({'fixture': {'rows': rows, 'catalog': catalog, 'inv': inv, 'demand': demand, 'sold': {'Gab7c8b3d': 5}}, 'test_now': now}, kit)
    assert out['our_sales6'] == 1, out
    assert out['our_profit6'] == 2710, out
    assert abs(out['cover'] - 0.667) < 0.01, out
    assert out['demand6'] == 2 and out['demand_none_words'] == ['없는'], out
    top = {p['sku']: p for p in out['plan_top12']}
    assert top['Gab7c8b3d']['target'] == 3, out
    assert all(p['target'] <= 3 for p in out['plan_top12']), out
    out2 = run({'fixture': {'rows': rows, 'catalog': catalog, 'inv': inv, 'demand': demand, 'waste': {'Gab7c8b3d': 0.5}}, 'test_now': now}, kit)
    assert 'Gab7c8b3d' not in {p['sku'] for p in out2['plan_top12']}, out2
    out3 = run({'fixture': {'rows': rows, 'catalog': catalog, 'inv': inv, 'demand': demand}, 'test_now': now}, kit)
    assert out3['plan_top12'][0]['target'] == 1 and out3['cut'] is False, out3
    rows2 = rows + [{'seq': 7, 'ts': now - 160, 'type': 'expire', 'data': {'shop': me, 'cost': 9000, 'units': ['u9'], 'skus': ['Gab7c8b3d']}}]
    out4 = run({'fixture': {'rows': rows2, 'catalog': catalog, 'inv': inv, 'demand': demand, 'sold': {'Gab7c8b3d': 5}}, 'test_now': now}, kit)
    assert out4['cut'] is True and out4['our_expired6'] == 9000 and out4['plan_top12'][0]['target'] == 1, out4
    out5 = run({'fixture': {'rows': rows2, 'catalog': catalog, 'inv': inv, 'demand': demand, 'waste': {'Gab7c8b3d': 0.3}}, 'test_now': now}, kit)
    assert out5['plan_top12'] == [] and out5['waste_limit'] == 0.25, out5
    g = run.__globals__
    assert g['_waste']([{'sku': 'a', 'waste': 0.1, 'our_sup': 3, 'our_waste': 0.5}, {'sku': 'b', 'waste': 0.2, 'our_sup': 2, 'our_waste': 1.0}, {'sku': 'c', 'waste': 0.3, 'our_sup': 5, 'our_waste': None}]) == {'a': 0.5, 'b': 0.2, 'c': 0.3}
    assert g['_sold']([[now - 10, me, 1, 'x', 'B'], [now - 90000, me, 1, 'x', 'B'], [now - 5, 'other', 1, 'x', 'B'], [now - 3, me, 1, 'y', 'C']], me, now) == {'x': 1, 'y': 1}
