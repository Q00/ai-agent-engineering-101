def test(run, kit):
    o = run({'_own': {'plan': [{'sku': 'A', 'qty': 34, 'fast': True}, {'sku': 'B', 'qty': 12, 'fast': True}, {'sku': 'C', 'qty': 5}, {'sku': 'D', 'qty': 4, 'fast': True}], 'have': {'A': 14, 'B': 10, 'D': 9}}}, kit)['own']
    assert o == [['A', 12, 3], ['B', 3, 3]], o
    f = run({'_fast': {'pj': [{'sku': 'E', 'qty': 3, 'why': 'mkt3h:9'}], 'have': {}}}, kit)['fast']
    assert f and f[0][0] == 'E', f
    assert run({'_gate': {'units': 300, 'shelf_target': 305, 'scost': 1300000, 'cap': 400000, 'ceil': 1200000}}, kit)['gate'] == 'ceiling'
    r = run({}, kit)
    assert r.get('test') is True, r
