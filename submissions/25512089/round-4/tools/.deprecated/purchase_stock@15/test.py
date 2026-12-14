def test(run, kit):
    assert run({'skus': [], 'qty': 1, 'live': True}, kit).get('ok') is False
    assert run({'skus': ['TESTSKU'], 'qty': 0}, kit).get('ok') is False
    assert run({'skus': ['TESTSKU'], 'qty': 1, 'live': True, 'expected_sale_price': 1000, 'owner_authorization': '{}'}, kit).get('ok') is False
    assert run({'skus': ['TESTSKU'], 'qty': 1, 'live': True, 'expected_sale_price': 1000, 'owner_authorization': '{"sku":"TESTSKU","qty":1,"max_total":1000}'}, kit).get('ok') is False
    q = run({'skus': ['TESTSKU'], 'qty': 1}, kit)
    assert isinstance(q, dict) and q.get('mode') in ('quote', None)
