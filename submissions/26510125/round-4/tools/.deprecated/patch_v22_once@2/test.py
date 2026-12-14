def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert r.get('changed') in (True, False)
