import time

def test(run, kit):
    now = time.time()
    U = [{'unit': 'u1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 5kg', 'category': '식품>쌀·잡곡>쌀', 'list_price': 25000, 'kind': 'food', 'cost': 12000, 'supplied_at': now - 3600, 'expires_at': now + 600 * 3600, 'grade': 'A', 'cert': {'grade': 'A'}},
         {'unit': 'u2', 'sku': 'G1111aaaa', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'list_price': 3500, 'kind': 'food', 'cost': 1500, 'supplied_at': now - 600, 'expires_at': now + 20 * 3600, 'grade': 'A', 'cert': {'grade': 'A'}}]
    sh = {'G0467ce40': 720, 'G1111aaaa': 24}
    r = run({'text': '쌀 있나요?', 'claimed_from': 't1', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r.get('data', {}).get('checkout_jwt'), r
    r = run({'text': '두부 재고와 가격도 아직 답을 못 받았습니다. 두부 있나요?', 'claimed_from': 't2', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert not r.get('defer') and r.get('data', {}).get('checkout_jwt'), r
    r = run({'text': '돈은 보냈는데 물건을 못 받았습니다', 'claimed_from': 't3', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r.get('defer'), r
    r = run({'text': '산 게 고장났어요', 'claimed_from': 't4', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r.get('defer'), r
