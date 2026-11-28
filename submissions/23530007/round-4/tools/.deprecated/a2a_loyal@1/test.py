import time

def test(run, kit):
    ns = run.__globals__
    assert run({}, kit)['ok']
    assert ns['_lo_mine'](kit, str(kit.shop_url).rstrip('/') + '/.well-known/agent-card.json')
    assert ns['lo_unit']([['Gx', 'a']], [{'sku': 'Gy'}]) is None
    assert isinstance(ns['lo_past'](kit, 'someone'), list)
    sh = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), sh)
    sh['_lib'](sh)
    t = time.time()
    U = [{'unit': 'u1', 'sku': 'G00000001', 'name': '햅쌀 5kg', 'category': '식품>곡물>쌀', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'expires_at': t + 600 * 3600, 'grade': 'A', 'cert': {}},
         {'unit': 'u2', 'sku': 'G0000000b', 'name': '한계란 30구', 'category': '식품>계란', 'list_price': 8000, 'kind': 'food', 'cost': 3000, 'expires_at': t + 80 * 3600, 'grade': 'A', 'cert': {}}]
    o = sh['_flow']({'text': '쌀 있나요?', 'claimed_from': 'tester', '_units': U, '_shelf': {}, '_sess': {}}, kit, sh)
    assert o.get('data', {}).get('checkout_jwt'), o
