def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict)
