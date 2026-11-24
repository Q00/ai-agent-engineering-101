def test(run, kit):
    inv = {'units': [{'unit': 'u1', 'sku': 'S1', 'name': '흰우유 1L', 'category': 'food', 'kind': 'food', 'list_price': 3000, 'cost': 1500, 'grade': 'A', 'expires_at': 2000000000, 'cert': 'c'}]}
    r = run({'text': '우유 있나요', 'claimed_from': 't', '_inv': inv}, kit)
    assert 'error' not in r, r
    assert r['state'] == 'completed' and r['data']['checkout_jwt'] and r['data']['price'] == 3000
