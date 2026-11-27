import time

def test(run, kit):
    r = run({}, kit)
    assert r.get('ok'), r
    now = int(time.time())
    U = [{'unit': 'x1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 씻어나온쌀 5kg', 'category': '식품>곡물>쌀', 'grade': 'A', 'list_price': 25000, 'kind': 'food', 'cost': 12000, 'supplied_at': now - 3600, 'expires_at': now + 600 * 3600, 'cert': {'grade': 'A'}}]
    ns = {}
    exec(open('tools/shop_a2a/logic.py').read(), ns)
    o = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tester', 'task_id': 't1', 'context_id': 'c1', 'history': [], '_units': U}, kit)
    assert o.get('reply'), o
    assert o.get('data') and o['data'].get('checkout_jwt'), o
    assert o.get('state') == 'completed', o
