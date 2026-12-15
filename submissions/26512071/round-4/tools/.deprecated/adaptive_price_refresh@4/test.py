def test(run,kit):
    r=run({},kit)
    assert isinstance(r,dict)
    assert r.get('state')=='rejected'
    assert r.get('reason')=='testing'
