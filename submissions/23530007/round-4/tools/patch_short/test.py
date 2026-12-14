def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    from_logic = run.__globals__['patch']
    s, n = from_logic("x={'id': uuid.uuid4().hex, 'shop_url': kit.shop_url, 'task': uuid.uuid4().hex,\n 'currency': 'credits', 'cert': u.get('cert'), 'k':1}", kit) if False else from_logic("x={'id': uuid.uuid4().hex, 'shop_url': kit.shop_url, 'task': uuid.uuid4().hex,\n 'currency': 'credits', 'cert': u.get('cert'), 'k':1}", )
    assert 'cert' not in s and 'currency' not in s and '[:12]' in s and n == 5