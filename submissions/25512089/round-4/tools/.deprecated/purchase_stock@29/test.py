def test(run, kit):
    q = run({'skus': ['G159be1f8'], 'qty': 1}, kit)
    assert q['ok'] and q['mode'] == 'quote'
    bad = run({'skus': ['G159be1f8'], 'qty': 1, 'live': True, 'expected_sale_price': 999999, 'owner_authorization': {'approved': False, 'sku': 'G159be1f8', 'qty': 1, 'max_total': 999999}}, kit)
    assert not bad['ok']
    assert not run({'skus': ['a', 'b'], 'qty': 1}, kit)['ok']
    assert not run({'skus': ['G159be1f8'], 'qty': 0}, kit)['ok']