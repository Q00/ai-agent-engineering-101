def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') in (True, False)