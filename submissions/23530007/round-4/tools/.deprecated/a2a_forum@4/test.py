import time

def test(run, kit):
    r = run({}, kit)
    assert r['ok'], r
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    now = time.time()
    u = {'unit': 'u1', 'sku': 'G1', 'name': '햅쌀 5kg', 'category': '쌀', 'list_price': 30000, 'kind': 'food', 'cost': 15000, 'supplied_at': now - 60, 'expires_at': now + 30 * 86400, 'grade': 'A', 'cert': {}}
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시뮬손님 t', '_units': [u], '_shelf': {'G1': 720}}, kit)
    assert '햅쌀' in str(out.get('reply', '')), out
