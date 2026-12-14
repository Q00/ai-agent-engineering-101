def test(run, kit):
    r=run({},kit)
    assert isinstance(r,str)
    assert len(r)<=1500
    x=run({'reset':True},kit)
    assert isinstance(x,str)