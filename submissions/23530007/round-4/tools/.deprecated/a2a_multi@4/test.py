def test(run, kit):
    r = run({}, kit)
    assert r['parts'] == ['쌀', '계란', '김치 필요해요'], r
    assert not any('안녕' in p for p in r['hi']) and r['hi'][0] == '쌀', r
    ns = {}
    for n in ('a2a_state', 'a2a_price', 'a2a_match'):
        exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
    for k, v in run.__globals__.items():
        if k.startswith(('mu_', 'MU_', '_mu', '_MU')):
            ns[k] = v
    U = ns['mu_fake'](kit, ns)
    h = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), h)
    o = h['run']({'text': '쌀 있나요?', 'claimed_from': 'tester1', '_units': U, '_shelf': {}, '_sess': {}, '_past': []}, kit)
    assert (o.get('data') or {}).get('checkout_jwt'), o
    now = __import__('time').time()
    c = {'ns': ns, 'kit': kit, 'who': 't', 'now': now, 'avail': U, 'Q': lambda u: ns['pr_quote'](u, {}, 0, {}, now), 'sd': 0.05,
         'sign': lambda u, q, p: kit.sign_jwt({'item': u['sku'], 'price': p, 'unit': u['unit']}, 'shop'),
         'save': lambda l: None, 'line': lambda u, q, p: '%s %s원' % (u['name'], p)}
    m = ns['mu_offer']('쌀이랑 계란, 김치 필요해요', c)
    cs = m['data']['checkouts']
    assert len(cs) == 3 and len({x['sku'] for x in cs}) == 3, m
    assert all(x['checkout_jwt'].count('.') == 2 for x in cs), cs
    m2 = ns['mu_offer']('안녕하세요, 쌀이랑 계란이랑 두부, 그리고 망고 있어요?', c)
    rp = m2['reply']
    assert len(m2['data']['checkouts']) == 2, m2
    assert '안녕' not in rp and '하세' not in rp and '은(는)' not in rp, rp
    assert '두부: 지금 없음' in rp and '망고: 지금 없음' in rp, rp
    t = '햅쌀 5kg (SKU G0467ce40)이나 비슷한 쌀 있나요? 상품명, SKU, 등급, 소비기한, 가격과 서명된 결제 영수증 부탁합니다'
    assert ns['mu_offer'](t, c) is None
