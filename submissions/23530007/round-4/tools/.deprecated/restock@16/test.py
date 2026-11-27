def test(run, kit):
    assert run({'_gate': {'units': 336, 'shelf_target': 310, 'scost': 1363654, 'cap': 400000, 'ceil': 1500000}}, kit)['gate'] == 'target'
    pj = [{'sku': 'Gab7c8b3d', 'qty': 12, 'why': 'mkt3h:31'}, {'sku': 'G5c96ee78', 'qty': 12, 'why': 'mkt3h:16'},
          {'sku': 'SLOW', 'qty': 3, 'why': 'mkt3h:1'}, {'sku': 'OUR', 'qty': 4, 'why': 'sold3h:2'}]
    have = {'Gab7c8b3d': 10, 'G5c96ee78': 12, 'SLOW': 0}
    f = run({'_fast': {'pj': pj, 'have': have}}, kit)['fast']
    d = {x[0]: x for x in f}
    assert 'Gab7c8b3d' in d and d['Gab7c8b3d'][1] >= 3 and d['Gab7c8b3d'][2] == 3, f
    assert 'G5c96ee78' not in d and 'OUR' not in d, f
    assert d.get('SLOW', [0, 0])[1] <= 3, f
    assert run({'_v': {'units': [{'grade': 'C'}], 'kind': 'goods', 'shh': 0}}, kit)['v'] == 'grade'
    return True
