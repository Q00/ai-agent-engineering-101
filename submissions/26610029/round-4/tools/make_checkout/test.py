def test(run, kit):
    assert 'error' in run({'unit': 'u', 'sku': 's', 'price': 1000, 'cost': 5000}, kit)
    r = run({'unit': 'u', 'sku': 's', 'price': 10000, 'cost': 5000, 'claim': 'A'}, kit)
    assert r['checkout_jwt'] and r['net'] == 9690
