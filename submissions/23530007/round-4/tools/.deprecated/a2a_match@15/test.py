def test(run, kit):
    assert run({}, kit)['ok']
    ns = {}
    exec(open('tools/a2a_new/logic.py').read(), ns)
    u = {'unit': 'u1', 'sku': 'G0467ce40', 'name': '햅쌀 5kg', 'category': '쌀·잡곡', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'supplied_at': '2026-11-27T10:00:00Z', 'expires_at': '2026-12-20T10:00:00Z', 'grade': 'A', 'cert': {}}
    r = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 't', '_units': [u]}, kit)
    assert r.get('reply'), r