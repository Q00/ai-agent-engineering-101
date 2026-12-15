def test(run, kit):
    r = run({}, kit)
    assert r['parts'] == ['쌀', '계란', '김치 필요해요'], r
    assert not any('안녕' in p for p in r['hi']) and r['hi'][0] == '쌀', r
    assert r['en'][0] == '쌀' and '계란' in r['en'][1], r
    assert r['nl'] == ['계란', '우유', '김치'], r
    import re
    g = run.__globals__
    assert re.search(g['MU_EXC'], '우유 빼고 주세요').group(1) == '우유'
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    U = lambda i, s, n, c, lp: {'unit': 'u%d' % i, 'sku': s, 'name': n, 'category': c, 'list_price': lp, 'kind': 'food', 'cost': lp // 2, 'supplied_at': 1795580000, 'expires_at': 1797000000, 'grade': 'A', 'cert': {}}
    us = [U(1, 'Gr', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000), U(2, 'Ge', '계란 10구', '식품>우유·계란>계란', 6000), U(3, 'Ge', '계란 10구', '식품>우유·계란>계란', 6000)]
    o = ns['run']({'text': '쌀 있나요?', 'claimed_from': 't', '_units': us, '_shelf': {'Gr': 720, 'Ge': 720}, '_sess': {}, '_past': []}, kit)
    assert (o.get('data') or {}).get('checkout_jwt'), o
