def test(run, kit):
    assert run({}, kit)['ok']
    ns = {}
    exec(compile(open('tools/shop_a2a/logic.py').read(), 'shop_a2a', 'exec'), ns)
    U = [{'unit': 't1', 'sku': 'G00000001', 'name': '2026년 햅쌀 씻어나온쌀 5kg', 'category': '식품>곡물>쌀', 'grade': 'B', 'kind': 'food', 'list_price': 20000, 'cost': 9000, 'supplied_at': 1795600000, 'expires_at': 1798000000, 'cert': {}}]
    r = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'an agent 시험손님', 'task_id': 't1', 'context_id': 'c1', 'history': [], '_units': U}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
    assert 'checkout' in str(r.get('data')), r
