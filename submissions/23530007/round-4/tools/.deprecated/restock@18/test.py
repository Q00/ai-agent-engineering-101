def test(run, kit):
    assert run({'_gate': {'units': 10, 'shelf_target': 20, 'scost': 100, 'cap': 200, 'ceil': 300}}, kit)['gate'] == 'go'
    assert run({'_gate': {'units': 30, 'shelf_target': 20, 'scost': 250, 'cap': 200, 'ceil': 300}}, kit)['gate'] == 'target'
    assert run({'_win': {'d': {'100': {'all': 5, 'fast': 3, 'fill': 1, 't': 1}}, 'k': '100'}}, kit)['win'] == [5, 3, 1]
    assert run({'_win': {'d': {'100': 'bad'}, 'k': '100'}}, kit)['win'] == [0, 0, 0]
    assert run({'_win': {'d': {}, 'k': '7'}}, kit)['win'] == [0, 0, 0]
    o = run({'_own': {'plan': [{'sku': 'Ga', 'qty': 10, 'fast': True}, {'sku': 'Gb', 'qty': 2}], 'have': {'Ga': 4}}}, kit)['own']
    assert o == [['Ga', 6, 3]], o
    f = run({'_fast': {'pj': [{'sku': 'Gx', 'why': 'mkt3h:10'}], 'have': {}}}, kit)['fast']
    assert f and f[0][0] == 'Gx', f
    assert run({'_v': {'units': [{'grade': 'C'}], 'kind': 'goods', 'shh': 0}}, kit)['v'] == 'grade'
    r = run({}, kit)
    assert r.get('test') is True, r
