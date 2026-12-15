def test(run, kit):
    now = 1795590901
    me = 'kcwarni-mart'
    url = 'https://die-assists-strategies-ver.trycloudflare.com'
    F = lambda s, n, h: {'sku': s, 'name': n, 'kind': 'food', 'shelf_hours': h}
    catalog = [F('Gab7c8b3d', '계란', 720), F('G02f9f99c', '총각김치', 168), {'sku': 'G00327e80', 'name': '소파', 'kind': 'goods'},
               F('Ga', '칼국수', 720), F('Gb', '둥굴레', 720), F('Gc', '둥굴레2', 720), F('Gd', '새우', 720), F('Ge', '된장', 720),
               F('Gf', '두부', 24), F('Gg', '시금치', 720), F('Gh', '두유', 120), F('Gj', '멸치', 720), {'sku': 'Gi', 'name': '커튼', 'kind': 'goods'}]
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
    D = lambda s, n, p: {'sku': s, 'name': s, 'n': n, 'med': p, 'grade': {'B': p, 'C': int(p * 0.7)}}
    S = lambda s, c, m: {'sku': s, 'cost_med24': c, 'cost_min24': m, 'sup': 10, 'waste': 0.0, 'our_sup': 0, 'our_waste': None}
    intel = {'at': now - 600,
             'demand24': [D('Ga', 24, 6200), D('Gb', 210, 2563), D('Gc', 210, 2563), D('Gd', 2, 3000), D('Ge', 5, 14181), D('Gf', 55, 3550),
                          D('Gg', 75, 9000), D('Gh', 30, 10000), D('Gj', 5, 6231), D('Gi', 9, 9900), D('Gx', 9, 9900)],
             'supply': [S('Ga', 4230, 3900), S('Gb', 2201, 1900), S('Gc', 2201, 2000), S('Gd', 1486, 1400), S('Ge', 11142, 10000), S('Gf', 2523, 2000),
                        S('Gg', 5000, 4000), S('Gh', 6000, 5500), S('Gj', 5000, 4800), S('Gi', 1000, 900)]}
    fx = lambda **o: {'fixture': dict({'rows': rows, 'catalog': catalog, 'inv': inv, 'demand': demand}, **o), 'test_now': now}
    # 6 h fallback (no market_intel): our sales and the plan from the ledger, n x 4
    out = run(fx(sold={'Gab7c8b3d': 5}), kit)
    assert out['our_sales6'] == 1 and out['our_profit6'] == 2710, out
    assert abs(out['cover'] - 0.667) < 0.01 and out['demand6'] == 2 and out['demand_none_words'] == ['없는'], out
    assert out['plan_source'] == '6h' and out['min_margin'] == 0.12, out
    p = out['plan_top12']
    assert [x['sku'] for x in p] == ['Gab7c8b3d'] and p[0]['target'] == 5 and p[0]['n'] == 8 and p[0]['max_unit_cost'] == 6950 and p[0]['margin'] == 0.557, p
    out3 = run(fx(), kit)
    assert out3['plan_top12'][0]['target'] == 3, out3
    assert run(fx(waste={'Gab7c8b3d': 0.3}, sold={'Gab7c8b3d': 5}), kit)['plan_top12'] == []
    # 24 h stats: ordered by expected margin; caps keep 12% over cost
    o = run(fx(intel=intel), kit)
    assert o['plan_source'] == '24h', o
    got = [(x['sku'], x['target'], x['max_unit_cost']) for x in o['plan_top12']]
    assert got == [('Gg', 5, 7370), ('Gh', 2, 8209), ('Ga', 5, 5018), ('Ge', 3, 11720), ('Gj', 2, 5044), ('Gb', 2, 1964)], got   # Gb margin just below 0: stays 2
    # v8: long-shelf, popular, no waste, margin 0..12% -> 5 (was 2); with our waste 10% or a 168 h shelf it stays 2
    i8 = dict(intel, demand24=intel['demand24'] + [D('Gk', 40, 3200)], supply=intel['supply'] + [S('Gk', 2700, 2400)])
    tg = lambda o: {x['sku']: x['target'] for x in o['plan_top12']}
    o8 = run(fx(intel=i8, catalog=catalog + [F('Gk', '쌀', 720)]), kit)
    assert tg(o8).get('Gk') == 5 and tg(o8).get('Gb') == 2, o8['plan_top12']
    assert tg(run(fx(intel=i8, catalog=catalog + [F('Gk', '쌀', 720)], waste={'Gk': 0.1}), kit)).get('Gk') == 2
    assert tg(run(fx(intel=i8, catalog=catalog + [F('Gk', '쌀', 168)]), kit)).get('Gk') == 2
    assert all(x['max_unit_cost'] * 1.12 <= x['med'] * 0.95 * 0.99 - 210 + 1 for x in o['plan_top12']), got
    o2 = run(fx(intel=intel, sold={'Gd': 1}), kit)
    assert [x['sku'] for x in o2['plan_top12']][0] == 'Gd' and o2['plan_top12'][0]['target'] == 3, o2['plan_top12']
    o3 = run(fx(intel=intel, waste={'Ga': 0.1, 'Gg': 0.3}), kit)
    a = {x['sku']: x for x in o3['plan_top12']}
    assert a['Ga']['target'] == 5 and abs(a['Ga']['margin'] - 0.196) < 0.001 and 'Gg' not in a, o3['plan_top12']
    o4 = run(fx(intel=intel, tune={'price_factor': 0.95, 'sku_factor': {'Ga': 0.8}}), kit)
    a = {x['sku']: x for x in o4['plan_top12']}
    assert a['Ga']['target'] == 5 and a['Ga']['max_unit_cost'] == 4196, a['Ga']   # v8: margin still >= 0 -> 5; the cap follows sku_factor
    o6 = run(fx(intel=intel, tune={'price_factor': 0.95, 'sku_factor': {'Ga': 0.7}}), kit)
    assert {x['sku']: x['target'] for x in o6['plan_top12']}.get('Ga') in (None, 2), o6['plan_top12']   # margin below 0: not 5
    o5 = run(fx(intel=dict(intel, at=now - 4 * 3600)), kit)
    assert o5['plan_source'] == '6h' and [x['sku'] for x in o5['plan_top12']] == ['Gab7c8b3d'], o5
    # our sealed sales are opened and counted
    rs = rows + [{'seq': 9, 'ts': now - 90, 'type': 'settle', 'data': {'order': 'o1', 'shop': url, 'sealed': 'h'}}]
    o9 = run(fx(rows=rs, sealed={'9': {'sku': 'Gab7c8b3d', 'amount': 8000, 'unit': 'u1', 'shop': url}}), kit)
    assert o9['our_sales6'] == 2 and o9['settles6'] == 4, o9
    g = run.__globals__
    assert g['_waste']([{'sku': 'a', 'waste': 0.1, 'our_sup': 3, 'our_waste': 0.5}, {'sku': 'b', 'waste': 0.2, 'our_sup': 2, 'our_waste': 1.0}, {'sku': 'c', 'waste': 0.3, 'our_sup': 5, 'our_waste': None}]) == {'a': 0.5, 'b': 0.2, 'c': 0.3}
    assert g['_sold']([[now - 10, me, 1, 'x', 'B'], [now - 90000, me, 1, 'x', 'B'], [now - 5, 'other', 1, 'x', 'B'], [now - 3, me, 1, 'y', 'C']], me, now) == {'x': 1, 'y': 1}
    return got
