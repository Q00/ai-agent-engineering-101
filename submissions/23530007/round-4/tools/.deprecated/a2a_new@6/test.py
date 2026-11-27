import time
def test(run, kit):
    now = time.time()
    U = [{'unit': 'u1', 'sku': 'G11111111', 'name': '국산콩 실큰두부 300g', 'category': '두부', 'list_price': 4000, 'kind': 'food', 'cost': 2000, 'supplied_at': now - 12 * 3600, 'expires_at': now + 60 * 3600, 'grade': 'A', 'cert': {'x': 1}},
         {'unit': 'u2', 'sku': 'G22222222', 'name': '햅쌀 백미 쌀 2kg', 'category': '곡물', 'list_price': 7700, 'kind': 'food', 'cost': 4000, 'supplied_at': now - 24 * 3600, 'expires_at': now + 600 * 3600, 'grade': 'A', 'cert': {'x': 2}}]
    L = {'unit': 'u1', 'sku': 'G11111111', 'price': 3300, 't': now - 30}
    for t in ('grade가 null이네요', '수량은요?'):
        r = run({'text': t, 'data': {}, 'claimed_from': '시뮬손님9', '_units': U, '_sess': {}, '_past': [], '_last': L}, kit)
        assert r.get('data', {}).get('checkout_jwt') and r['data']['price'] == 3300 and '인증서의 grade' in r['reply'], r
    r = run({'text': '세탁세제 있나요?', 'data': {}, 'claimed_from': '시뮬손님9', '_units': U, '_sess': {}, '_past': [], '_last': None}, kit)
    assert r['reply'].startswith('죄송합니다') and '두부' in r['reply'] and not r.get('data'), r
    r = run({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시뮬손님9', '_units': U, '_sess': {}, '_past': []}, kit)
    assert r.get('data'), r
