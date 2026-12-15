def test(run, kit):
    if kit.testing:
        return
    x=run({},kit)
    assert x is not None
