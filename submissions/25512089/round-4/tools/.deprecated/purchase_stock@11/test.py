def test(run, kit):
    assert run({'skus': [], 'qty': 1}, kit)['ok'] is False
    assert run({'skus': ['A', 'B'], 'qty': 1}, kit)['ok'] is False
    assert run({'skus': ['A'], 'qty': 0}, kit)['ok'] is False
    assert run({'skus': ['A'], 'qty': 21}, kit)['ok'] is False
    assert run({'skus': ['A'], 'qty': 1, 'live': 'yes'}, kit)['ok'] is False
    assert run({'skus': ['A'], 'qty': 1, 'live': True, 'expected_sale_price': 999999, 'owner_authorization': {'approved': False}}, kit)['ok'] is False
    assert run({'skus': ['A'], 'qty': 1, 'live': True, 'expected_sale_price': 999999, 'owner_authorization': {'approved': True}}, kit)['ok'] is False
