def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict)
    assert len(x)==7
