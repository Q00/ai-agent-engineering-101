import time

def test(run, kit):
    t = time.time()
    U = [{'unit': 'u1', 'sku': 'G00000001', 'name': '햅쌀 5kg', 'category': '식품>곡물>쌀', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'expires_at': t + 600 * 3600, 'grade': 'A', 'cert': {}},
         {'unit': 'u2', 'sku': 'G0000000b', 'name': '한계란 30구', 'category': '식품>계란', 'list_price': 8000, 'kind': 'food', 'cost': 3000, 'expires_at': t + 80 * 3600, 'grade': 'A', 'cert': {}}]
    o = run({'text': '쌀 있나요?', 'claimed_from': 'tester', '_units': U, '_shelf': {}, '_sess': {}, '_past': [['G0000000b', '계란']]}, kit)
    assert o.get('data', {}).get('checkout_jwt'), o
    assert '2번' in o['reply'] and '지난번' in o['reply'], o
    o = run({'text': '쌀 있나요?', 'claimed_from': 'tester', '_units': U, '_shelf': {}, '_sess': {}}, kit)
    assert o.get('data', {}).get('checkout_jwt'), o
    o = run({'text': '쌀이랑 계란 있나요?', 'claimed_from': 'tester', '_units': U, '_shelf': {}, '_sess': {}, '_past': []}, kit)
    assert o.get('data', {}).get('checkout_jwt'), o
    o = run({'text': '서명된 결제 영수증 주세요, 계란', 'claimed_from': 'x', '_units': U, '_shelf': {}, '_sess': {}}, kit)
    assert o.get('data', {}).get('checkout_jwt'), o
