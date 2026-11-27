def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') or r.get('why') == 'already', r