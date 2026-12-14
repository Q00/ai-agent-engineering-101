def test(run, kit):
    r=run({},kit)
    assert isinstance(r,str)
    assert len(r)<=1500