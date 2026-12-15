def test(run, kit):
    inv = {'units': [{'unit': 'u1', 'sku': 'EGG', 'grade': 'B', 'cost': 6300}, {'unit': 'u2', 'sku': 'W', 'grade': 'A'}]}
    r = run({'sku': 'EGG', '_inventory': inv}, kit)
    assert r['ok'] and r['count'] == 1 and r['items'][0]['unit'] == 'u1', r
    assert run({'sku': '', '_inventory': inv}, kit)['count'] == 2
    assert run({'sku': 'X', '_inventory': inv}, kit)['count'] == 0
    return 'ok'
