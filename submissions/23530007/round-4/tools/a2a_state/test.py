def test(run, kit):
    r = run({}, kit)
    assert r['A20'] is False and r['C10'] is False and r['B7'] is False, r
    assert r['C5'] is True and r['C2'] is True and r['B2'] is True, r
    assert r['goods'] is False and r['old'] is False, r
    ns = {}
    exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
    assert callable(ns['st_inventory']) and callable(ns['st_stale'])