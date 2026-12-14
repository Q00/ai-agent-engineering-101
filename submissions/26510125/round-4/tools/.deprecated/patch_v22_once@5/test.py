def test(run, kit):
    if not kit.testing:
        return
    r=run({},kit)
    assert isinstance(r,dict)
