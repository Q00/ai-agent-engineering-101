import copy


def test(run, kit):
    g = run.__globals__
    book0 = {'note': 'keep', 'by_sku': {
        'S1': {'u1': {'ask': 3000, 'floor': 540, 'haggle_min': 2550, 'grade': 'C', 'x': 1},
               'u2': {'ask': 5000, 'floor': 560, 'grade': 'B'}},
        'G08f8a849': {'r1': {'ask': 12500, 'floor': 635, 'grade': 'C'}}}}
    store = {'b': copy.deepcopy(book0)}
    g['load_prices'] = lambda: copy.deepcopy(store['b'])
    g['save_prices'] = lambda b: store.update({'b': copy.deepcopy(b)})
    g['load_ask_floor'] = lambda: {'S1': {'C': 4000}}
    g['load_inventory'] = lambda k: {'units': [
        {'sku': 'S1', 'unit': 'u1', 'grade': 'C'},
        {'sku': 'S1', 'unit': 'u2', 'grade': 'B'},
        {'sku': 'G08f8a849', 'unit': 'r1', 'grade': 'C'}]}
    r = run({'overrides': [{'sku': 'G08f8a849', 'grade': 'A', 'ask': 18300},
                           {'sku': 'S1', 'grade': 'C', 'ask': 4321},
                           {'sku': 'S1', 'grade': 'B', 'ask': 100},
                           {'sku': 'S1', 'grade': 'C', 'ask': 3900},
                           {'sku': 'G08f8a849', 'grade': 'B', 'ask': 17000}]}, kit)
    assert r['ok'] is True, r
    b = store['b']
    # (a) default with no A unit held
    assert b['by_sku_grade']['G08f8a849']['A']['ask'] == 18300, b
    assert any(d['sku'] == 'G08f8a849' and d['grade'] == 'A' and d['status'] == 'default_set'
               for d in r['defaults_set']), r
    assert r['changed'] == [{'sku': 'S1', 'unit': 'u1', 'grade': 'C', 'ask': 4321}], r
    assert r['changed_count'] == 1
    # (b) under the fee floor, under ask_floor, under the rice floor
    reasons = ' '.join(x['reason'] for x in r['rejected'])
    assert len(r['rejected']) == 3, r
    assert 'below floor' in reasons and 'ask_floor' in reasons, r
    # (c) readback equals what was written
    assert r['readback_ok'] is True, r
    assert r['readback']['by_sku_grade']['G08f8a849']['A']['ask'] == 18300
    assert r['readback']['units']['u1'] == 4321
    e = b['by_sku']['S1']['u1']
    assert e['ask'] == 4321 and type(e['ask']) is int and e['floor'] == 43 + 510 and e['x'] == 1
    assert e['haggle_min'] == max(4000, round(4321 * 0.85))
    assert b['by_sku']['S1']['u2']['ask'] == 5000 and b['note'] == 'keep'
    # (d) a new A unit with no per-unit row prices at 18300 through the lookup
    lk = g['lookup_ask'](b, 'G08f8a849', 'u-new', 'A')
    assert lk and lk['ask'] == 18300 and lk['source'] == 'default', lk
    assert g['lookup_ask'](b, 'S1', 'u1', 'C')['source'] == 'unit'
    # remove: only unheld skus
    store['b']['by_sku']['OLD'] = {'z': {'ask': 900}}
    r4 = run({'remove': ['OLD', 'S1']}, kit)
    assert r4['removed'] == ['OLD'] and 'S1' in store['b']['by_sku'], r4
    r2 = run({'overrides': []}, kit)
    assert r2['ok'] is False and 'error' in r2
    def boom(k):
        raise RuntimeError('HTTP 500')
    g['load_inventory'] = boom
    r3 = run({'overrides': [{'sku': 'S1', 'grade': 'C', 'ask': 4500}]}, kit)
    assert r3['ok'] is False and 'inventory' in r3['error']
