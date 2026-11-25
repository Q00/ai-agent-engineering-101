import time
def test(run, kit):
    now = time.time()
    us = [{'unit': 'u1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 5kg', 'category': '식품/쌀·잡곡/쌀', 'list_price': 25000, 'kind': 'food', 'cost': 10000, 'expires_at': now + 20 * 86400, 'grade': 'A', 'cert': {}},
          {'unit': 'u2', 'sku': 'S2', 'name': '유정란 10구', 'category': '식품/계란', 'list_price': 6000, 'kind': 'food', 'cost': 2500, 'expires_at': now + 80 * 3600, 'grade': 'A', 'cert': {}}]
    t = time.time()
    r = run({'text': '쌀 있나요? 서명된 결제 영수증도 부탁드려요', 'data': {}, 'claimed_from': 'x', '_units': us, '_shelf': {'G0467ce40': 720, 'S2': 96}, '_sess': {}}, kit)
    assert time.time() - t < 1.0
    assert r.get('data', {}).get('sku') == 'G0467ce40', r
    assert 'defer' not in r
    r2 = run({'text': '산 물건이 고장났어요', 'data': {}, 'claimed_from': 'x', '_units': us, '_shelf': {}, '_sess': {}}, kit)
    assert r2.get('defer'), r2
