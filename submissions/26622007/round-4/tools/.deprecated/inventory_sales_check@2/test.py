def test(run, kit):
    inv = {'balance': 1, 'units': [{'unit': 'u1', 'sku': 'EGG', 'grade': 'B'}, {'unit': 'u2', 'sku': 'EGG', 'grade': 'C'}]}
    led = [{'kind': 'settle', 'data': {'sku': 'EGG', 'grade': 'B', 'amount': 10000}},
           {'kind': 'settle', 'data': {'sku': 'EGG', 'grade': 'B', 'amount': 10200}},
           {'kind': 'settle', 'data': {'order': 'o-sealed'}}]
    r = run({'_inventory': inv, '_ledger': led}, kit)
    assert r['ok'] and r['count'] == 2, r
    b = [i for i in r['items'] if i['grade'] == 'B'][0]
    assert b['median_price'] == 10200 and b['settles'] == 2, b
    assert [i for i in r['items'] if i['grade'] == 'C'][0]['median_price'] is None
    return 'ok'
