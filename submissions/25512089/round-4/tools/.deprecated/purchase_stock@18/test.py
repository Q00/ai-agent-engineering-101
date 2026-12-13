def test(run, kit):
    q = run({'skus': ['TESTSKU'], 'qty': 1, 'live': False}, kit)
    assert q.get('ok') is True and q.get('live') is False
    bad = run({'skus': ['TESTSKU'], 'qty': 1, 'live': True, 'expected_sale_price': 999, 'owner_authorization': '{"sku":"OTHER","qty":1,"max_total":9999}'}, kit)
    assert bad.get('ok') is False
    malformed = run({'skus': ['TESTSKU'], 'qty': 1, 'live': True, 'expected_sale_price': 999, 'owner_authorization': '{"sku":"TESTSKU","qty":"bad","max_total":9999}'}, kit)
    assert malformed.get('ok') is False
    return True