def test(run, kit):
    g = run.__globals__
    book = {'note': 'keep', 'by_sku': {
        'S1': {'u1': {'ask': 3000, 'floor': 540, 'haggle_min': 2550, 'grade': 'C', 'x': 1},
               'u2': {'ask': 5000, 'floor': 560, 'grade': 'B'}},
        'S2': {'u9': {'ask': 7000, 'floor': 580, 'haggle_min': 6000, 'grade': 'C'}}}}
    saved = {}
    g['load_prices'] = lambda: book
    g['save_prices'] = lambda b: saved.update({'b': b})
    g['load_inventory'] = lambda k: {'units': [
        {'sku': 'S1', 'unit': 'u1', 'grade': 'C'},
        {'sku': 'S1', 'unit': 'u2', 'grade': 'B'},
        {'sku': 'S2', 'unit': 'u9', 'grade': 'C'}]}
    r = run({'overrides': [{'sku': 'S1', 'grade': 'C', 'ask': 4321},
                           {'sku': 'S1', 'grade': 'A', 'ask': 9000},
                           {'sku': 'S1', 'grade': 'B', 'ask': 100}]}, kit)
    assert r['ok'] is True, r
    assert r['changed'] == [{'sku': 'S1', 'unit': 'u1', 'grade': 'C', 'ask': 4321}], r
    assert len(r['skipped']) == 2, r
    b = saved['b']
    e = b['by_sku']['S1']['u1']
    assert e['ask'] == 4321 and type(e['ask']) is int
    assert e['floor'] == 43 + 510
    assert e['haggle_min'] == round(4321 * 0.85)
    assert e['x'] == 1
    assert b['by_sku']['S1']['u2']['ask'] == 5000
    assert b['by_sku']['S2'] == {'u9': {'ask': 7000, 'floor': 580, 'haggle_min': 6000, 'grade': 'C'}}
    assert b['note'] == 'keep'
    r2 = run({'overrides': []}, kit)
    assert r2['ok'] is False and 'error' in r2
    def boom(k):
        raise RuntimeError('HTTP 500')
    g['load_inventory'] = boom
    r3 = run({'overrides': [{'sku': 'S1', 'grade': 'C', 'ask': 4000}]}, kit)
    assert r3['ok'] is False and 'inventory' in r3['error']
