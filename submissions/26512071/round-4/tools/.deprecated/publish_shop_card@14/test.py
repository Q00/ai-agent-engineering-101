def test(run,kit):
    r=run({},kit)
    assert r.get('ok') is True and r.get('testing') is True
