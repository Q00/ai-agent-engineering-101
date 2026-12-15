def test(run, kit):
    assert run({}, kit)['ok']
    import time
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    r = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '테스트손님', 'task_id': 't1', 'context_id': 'c1', 'history': []}, kit)
    assert isinstance(r, dict) and isinstance(r.get('reply'), str) and r['reply'], r
    assert r.get('state') != 'rejected' and not r.get('defer'), r
