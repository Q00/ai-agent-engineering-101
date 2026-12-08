def test(run, kit):
    good = {'total': 8000, 'now': 1000000, 'units': [{'sku': 'X', 'qty': 2, 'expires_at': 1000000 + 48 * 3600}]}
    r = run({'sku': 'X', 'qty': 2, 'sale_price': 6000, 'quote_snapshot': good}, kit)
    assert r['ok'] is True, r
    assert r['accounting']['profit'] > 0, r
    short = {'total': 8000, 'now': 1000000, 'units': [{'sku': 'X', 'qty': 1, 'expires_at': 1000000 + 3600}]}
    r2 = run({'sku': 'X', 'qty': 1, 'sale_price': 6000, 'quote_snapshot': short}, kit)
    assert r2['ok'] is False, r2
    thin = {'total': 11900, 'now': 1000000, 'units': [{'sku': 'X', 'qty': 2, 'expires_at': 1000000 + 48 * 3600}]}
    r3 = run({'sku': 'X', 'qty': 2, 'sale_price': 6000, 'quote_snapshot': thin}, kit)
    assert r3['ok'] is False, r3
    r4 = run({'sku': 'X', 'qty': 1, 'sale_price': 6000}, kit)
    assert r4.get('ok') is not True, r4
