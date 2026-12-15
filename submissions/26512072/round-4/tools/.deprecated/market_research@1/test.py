def test(run, kit):
    if not kit.testing: return
    x=run({},kit)
    assert isinstance(x,dict)
