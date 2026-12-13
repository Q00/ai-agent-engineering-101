def test(run, kit):
    assert run({'skus': [], 'qty': 1}, kit)['ok'] is False
    assert run({'skus': ['G159be1f8'], 'qty': 0}, kit)['ok'] is False
    assert run({'skus': ['G159be1f8'], 'qty': 21}, kit)['ok'] is False
    assert run({'skus': ['G159be1f8'], 'qty': 1, 'live': True}, kit)['ok'] is False
    assert run({'skus': ['G159be1f8'], 'qty': 1, 'live': True, 'owner_authorization': {}, 'expected_sale_price': 100}, kit)['ok'] is False
    return {'validation': 'passed'}
