def test(run, kit):
    x=run({},kit)
    assert x['status']==200
