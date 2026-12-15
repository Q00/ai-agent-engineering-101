def test(run, kit):
    r = run({}, kit)
    assert r['ok'], r
    ns = {}
    exec(open('tools/shop_a2a/logic.py').read(), ns)
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'an agent 시험손님-0001', 'task_id': 't1', 'context_id': 'c1', 'history': []}, kit)
    assert isinstance(out, dict) and not out.get('defer'), out
    assert out.get('reply'), out
    assert out.get('data') or out.get('state') == 'input_required', out
