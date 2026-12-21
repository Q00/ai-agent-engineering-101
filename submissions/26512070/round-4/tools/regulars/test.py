def test(run,kit):
    r=run({},kit)
    assert isinstance(r,dict)
    assert r.get('path')=='data/regulars.json'
