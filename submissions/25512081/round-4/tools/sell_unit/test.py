def test(run, kit):
    r = run({'unit': 'u-test', 'sku': 'G00b8acf0', 'price': 5000, 'claim': 'B', 'warranty_hours': 24}, kit)
    assert 'checkout_jwt' in r, r
    assert r['shop_receives'] == 5000 - 50 - 210, r
    bad = run({'unit': 'u-test', 'sku': 'G00b8acf0', 'price': 100, 'claim': 'B'}, kit)
    assert 'error' in bad
    bad2 = run({'unit': 'u-test', 'sku': 'G00b8acf0', 'price': 5000, 'claim': 'X'}, kit)
    assert 'error' in bad2
