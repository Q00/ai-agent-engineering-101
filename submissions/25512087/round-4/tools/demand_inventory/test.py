def test(run, kit):
    r=run({},kit)
    assert '/api/demand' in r and '/api/inventory' in r
