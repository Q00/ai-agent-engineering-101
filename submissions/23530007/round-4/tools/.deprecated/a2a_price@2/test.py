def test(run, kit):
    r = run({}, kit)
    assert r['ok'], r
    ns = {}
    exec(open('tools/a2a_price/logic.py').read(), ns) if False else None
    ns = {'__name__': 'shop_flow'}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    now = __import__('time').time()
    u = {'unit': 'u1', 'sku': 'G1', 'name': '햅쌀 5kg', 'category': '식품>쌀/잡곡>쌀', 'list_price': 20000, 'kind': 'food',
         'cost': 9000, 'supplied_at': now - 600, 'expires_at': now + 20 * 86400, 'grade': 'A', 'cert': {'grade': 'A'}}
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tester', 'task_id': 't', 'context_id': 'c', 'history': [],
                     '_units': [u], '_shelf': {'G1': 720}, '_sess': {}}, kit)
    assert (out.get('data') or {}).get('checkout_jwt'), out
