def test(run, kit):
    r=run({},kit)
    assert r.get('ready') is True
