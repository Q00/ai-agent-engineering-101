def test(run, kit):
    inv = {'units': [{'unit': 'u1', 'sku': 'S1', 'name': '흰우유 1L', 'category': 'food', 'kind': 'food', 'list_price': 3000, 'cost': 1500, 'grade': 'A', 'expires_at': 4000000000, 'cert': {}}]}
    r = run({'text': '우유 있나요', 'claimed_from': 'x', '_inv': inv}, kit)
    assert r['state'] == 'completed' and r['data']['price'] <= 3000
    assert run({'text': '환불해주세요', 'claimed_from': 'x'}, kit).get('defer')