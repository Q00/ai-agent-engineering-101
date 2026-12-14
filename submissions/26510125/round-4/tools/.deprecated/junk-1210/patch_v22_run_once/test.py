def test(run, kit):
    r = run({}, kit)
    assert r["ready"] is True
