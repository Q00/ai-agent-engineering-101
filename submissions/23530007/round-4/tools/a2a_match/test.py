def test(run, kit):
    assert run({}, kit)['ok']
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    U = [{'unit': 'r1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 씻어나온쌀 5kg', 'category': '식품>곡물>쌀', 'kind': 'food', 'list_price': 30000, 'cost': 15000, 'grade': 'A', 'expires_at': 1900000000, 'supplied_at': 1795700000, 'cert': {}}]
    r = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시험손님', '_units': U}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
