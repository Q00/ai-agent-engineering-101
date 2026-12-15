def test(run, kit):
    inv = {'units': [{'sku': 'GA', 'grade': 'A', 'cost': 10000, 'list_price': 20000}, {'sku': 'GA', 'grade': 'B', 'cost': 8000, 'list_price': 20000}, {'sku': 'GX', 'grade': 'B', 'cost': 5000}]}
    r = run({'asks': {'GA': 12000}, 'grade_asks': {'GA': {'A': 18900, 'B': 14900}}, '_inv': inv}, kit)
    assert r['ok']
    assert r['asks']['GA'] == 18900
    assert {'sku': 'GX', 'grade': 'B'} in r['missing']
    r2 = run({'asks': {'GA': 100}, '_inv': inv}, kit)
    assert r2['asks']['GA'] >= 11700
    assert not run({'asks': {}}, kit)['ok']
