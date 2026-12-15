def test(run, kit):
    r = run({}, kit)
    assert r['published'] is True
