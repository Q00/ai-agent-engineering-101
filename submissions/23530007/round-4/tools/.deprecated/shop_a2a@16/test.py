import time

def test(run, kit):
    t = time.time()
    U = [{'unit': 'u1', 'sku': 'G00000001', 'name': '햅쌀 5kg', 'category': '식품>곡물>쌀', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'expires_at': t + 600 * 3600, 'grade': 'A', 'cert': {}},
         {'unit': 'u2', 'sku': 'G0000000b', 'name': '한계란 30구', 'category': '식품>계란', 'list_price': 8000, 'kind': 'food', 'cost': 3000, 'expires_at': t + 80 * 3600, 'grade': 'A', 'cert': {}}]
    a = {'claimed_from': 'tester', '_units': U, '_shelf': {}, '_sess': {}, '_past': [['G0000000b', '계란']]}
    o = run(dict(a, text='쌀 있나요?'), kit)
    assert o.get('data', {}).get('checkout_jwt') and '지난번' in o['reply'], o
    o = run(dict(a, text='계란 있으면 소비기한, 가격과 환불 조건을 알려주세요'), kit)
    assert o.get('data', {}).get('checkout_jwt'), o
    assert run(dict(a, text='산 계란이 상했어요 환불해 주세요'), kit) == {'defer': True}
    assert run(dict(a, text='답변을 아직 못 받았습니다. 계란'), kit).get('data')
    o = run(dict(a, text='서명된 결제 영수증 주세요, 쌀이랑 계란'), kit)
    assert o.get('data', {}).get('checkout_jwt'), o
