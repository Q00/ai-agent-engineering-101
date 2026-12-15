def test(run, kit):
    r=run({},kit)
    assert '/api/catalog' in r
    assert r['/api/catalog']['status']==200
