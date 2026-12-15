def test(run, kit):
    g = run.__globals__
    Q = g['pr_quote']
    now = 1000000
    P = {'price': {'match': {'Gab7c8b3d': {'A': 0.729, 'B': 0.674, '*': 0.674, 'n': 45}}}}
    e = {'sku': 'Gab7c8b3d', 'list_price': 8000, 'cost': 3000, 'grade': 'B', 'kind': 'food', 'expires_at': now + 80 * 3600, 'supplied_at': now - 3600}
    q = Q(e, {'Gab7c8b3d': 96}, 0, P, now)
    assert q['price'] <= 0.664 * 8000 + 5 and q['match'] == 0.674, q
    h = Q(dict(e, cost=4700), {'Gab7c8b3d': 96}, 0, P, now)
    assert h['price'] == g['pr_floor'](4700, 1.10) and h['price'] < 5600 and h['match'] == 0.674, h
    n = Q(dict(e, sku='X'), {'X': 96}, 0, P, now)
    assert n['match'] is None and n['price'] == 5600, n
    c = Q(dict(e, grade='C', cost=1000), {'Gab7c8b3d': 96}, 0, {'price': {'match': {'Gab7c8b3d': {'*': 0.3}}}}, now)
    assert c['match'] is None, c
    k = Q({'sku': 'G02f9f99c', 'list_price': 20000, 'cost': 8000, 'grade': 'A', 'kind': 'food', 'expires_at': now + 150 * 3600, 'supplied_at': now - 3600}, {'G02f9f99c': 168}, 0, {}, now)
    assert k['price'] == 14000, k
    import os
    if os.path.exists('tools/shop_a2a/logic.py'):
        ns = {}
        exec(open('tools/shop_a2a/logic.py').read(), ns)
        u = {'unit': 'u1', 'sku': 'R1', 'name': '햅쌀 5kg', 'category': '식품>곡물>쌀', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'grade': 'A', 'expires_at': now + 10 ** 7, 'supplied_at': now, 'cert': {}}
        r = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '점검손님', '_units': [u], '_shelf': {'R1': 720}}, kit)
        assert r.get('data') and r.get('state') == 'completed', r
    return True
