def test(run, kit):
    r=run({},kit)
    assert r['applied'] is False