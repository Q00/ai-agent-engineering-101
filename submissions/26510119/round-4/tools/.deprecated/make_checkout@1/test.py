def test(run, kit):
    r = run({'sku': 'G0132317a', 'unit': 'u-c530b0d1508d', 'cost': 5709, 'price': 13900, 'claim': 'B'}, kit)
    assert r['ok'] is True
    assert r['checkout_jwt'].count('.') == 2
    bad = run({'sku': 'G0132317a', 'unit': 'u-c530b0d1508d', 'cost': 5709, 'price': 5000}, kit)
    assert bad['ok'] is False
