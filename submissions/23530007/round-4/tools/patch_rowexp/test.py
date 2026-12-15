def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') or r.get('err') is None, r
