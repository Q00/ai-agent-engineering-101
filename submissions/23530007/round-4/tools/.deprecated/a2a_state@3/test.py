def test(run, kit):
    r = run({}, kit)
    assert r['A20'] is False, r
    assert r['C10'] is True, r
    assert r['B30'] is False and r['B2'] is True, r
    assert r['C26'] is True, r
    assert r['goods'] is False and r['old'] is False, r
    ns = {}
    exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
    assert callable(ns['st_inventory']) and callable(ns['st_stale'])
