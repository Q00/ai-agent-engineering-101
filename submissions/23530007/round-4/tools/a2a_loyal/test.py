def test(run, kit):
    ns = run.__globals__
    assert run({}, kit)['ok']
    assert ns['_lo_mine'](kit, str(kit.shop_url).rstrip('/') + '/.well-known/agent-card.json')
    b = {}
    ns['_lo_add'](b, {'buyer': 'Kim', 'sku': 'G1', 'name': '쌀'})
    assert b['kim'][0][0] == 'G1'
    assert isinstance(ns['_lo_priv']({}, 0), int)
    assert isinstance(ns['lo_past'](kit, 'someone'), list)
    sh = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), sh)
    o = sh['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tester', 'task_id': 't1', 'context_id': 'c1', 'history': []}, kit)
    assert isinstance(o, dict) and (o.get('reply') or o.get('defer')), o
