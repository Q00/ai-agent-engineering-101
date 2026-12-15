def test(run, kit):
    r = run({}, kit)
    assert '덤으로 시금치' in r['after'] and r['take'] == 100 and r['take_sku'] == 'G11111111', r
    assert r['again'] is None and r['log'] == 2, r
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    q = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시험손님8', 'task_id': 't', 'context_id': 'c', 'history': []}, kit)
    assert isinstance(q, dict) and (q.get('reply') or q.get('defer')), q
