def test(run, kit):
    r = run({}, kit)
    assert r['written'] is True
