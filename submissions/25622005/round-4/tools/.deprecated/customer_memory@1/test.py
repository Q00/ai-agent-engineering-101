def test(run, kit):
    r=run({},kit)
    assert r.get('ok') is True
    assert isinstance(r.get('profiles'),int)
