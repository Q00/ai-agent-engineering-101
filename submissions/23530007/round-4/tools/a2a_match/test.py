def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') is True, r
