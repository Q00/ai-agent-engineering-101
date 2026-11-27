def test(run, kit):
    r = run({}, kit)
    assert r.get('ok'), r
    ns = {}
    exec(open('tools/shop_a2a/logic.py').read(), ns)
    for q in ['쌀 있나요?', '계란 있어요?', '두부 주세요']:
        out = ns['run']({'text': q, 'data': {}, 'claimed_from': '시험손님', 'task_id': 't', 'context_id': 'c', 'history': []}, kit)
        assert isinstance(out, dict) and not out.get('defer'), out
        assert len(str(out.get('reply', ''))) > 10, out
        assert out.get('state') in ('completed', 'input_required'), out
