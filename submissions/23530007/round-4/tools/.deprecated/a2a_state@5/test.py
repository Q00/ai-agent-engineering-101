def test(run, kit):
    r = run({}, kit)
    assert r['A20'] is False and r['C10'] is False, r
    assert r['C2'] is True and r['B2'] is True, r
    assert r['goods'] is False and r['old'] is False, r
    ns = {}
    exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
    assert callable(ns['st_inventory']) and callable(ns['st_stale'])
    ns2 = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns2)
    for t in ['쌀 있나요?', '계란 2개 주세요']:
        r2 = ns2['run']({'text': t, 'data': {}, 'claimed_from': '시험손님s4'}, kit)
        assert isinstance(r2, dict) and r2.get('reply'), (t, r2)
        assert 'Traceback' not in str(r2.get('reply'))
