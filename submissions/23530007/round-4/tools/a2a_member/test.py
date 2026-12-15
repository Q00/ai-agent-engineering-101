import time
def test(run, kit):
    assert run({}, kit)['ok']
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    u = {'unit': 'r1', 'sku': 'Grice', 'name': '햅쌀 5kg', 'category': '식품>쌀·잡곡>쌀', 'list_price': 25000, 'kind': 'food', 'cost': 12000, 'supplied_at': time.time() - 100, 'expires_at': time.time() + 20 * 86400, 'grade': 'A', 'cert': {}}
    r = ns['run']({'text': '쌀 있나요?', 'claimed_from': 'tst', '_units': [u], '_shelf': {'Grice': 720}, '_sess': {}, '_past': []}, kit)
    assert (r.get('data') or {}).get('checkout_jwt'), r
