def test(run, kit):
    assert run({'_selftest': '쌀 있나요? 서명된 결제 영수증도 부탁드려요'}, kit)['defer'] is False
    assert run({'_selftest': '환불해 주세요'}, kit)['defer'] is True
    u = {'unit': 'u1', 'sku': 'G1234567', 'name': '햅쌀 5kg', 'category': 'food>쌀', 'list_price': 20000, 'kind': 'food', 'cost': 10000, 'supplied_at': 1795523000, 'expires_at': 1795523000 + 720 * 3600, 'grade': 'A', 'cert': {}}
    r = run({'text': '쌀 있나요? 서명된 결제 영수증도 부탁드려요', 'claimed_from': 'tester', '_inv': {'units': [u]}}, kit)
    assert r.get('data') and r['data']['price'] > 0, r