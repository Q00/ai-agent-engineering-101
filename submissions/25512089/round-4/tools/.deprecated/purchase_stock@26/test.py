def test(run, kit):
    assert run({'skus': [], 'qty': 1}, kit).get('ok') is False
    assert run({'skus': ['G159be1f8'], 'qty': 0}, kit).get('ok') is False
    assert run({'skus': ['G159be1f8'], 'qty': 1.0}, kit).get('ok') is False
    assert run({'skus': ['G159be1f8'], 'qty': 1, 'live': 'yes'}, kit).get('ok') is False
    assert run({'skus': ['G159be1f8'], 'qty': 1, 'live': True, 'expected_sale_price': 999999, 'owner_authorization': '{"approved": false, "sku": "G159be1f8", "qty": 1, "max_total": 999999}'}, kit).get('ok') is False
    assert run({'skus': ['G159be1f8'], 'qty': 1, 'live': True, 'expected_sale_price': 1, 'owner_authorization': '{"approved": true, "sku": "G159be1f8", "qty": 1, "max_total": 999999}'}, kit).get('ok') is False
