def test(run, kit):
    r=run({},kit)
    assert r["changed"] is False
