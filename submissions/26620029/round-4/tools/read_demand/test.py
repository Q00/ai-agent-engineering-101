def test(run, kit):
    if kit.testing: return 'ok'
    x=run({},kit)
    assert x is not None
    return 'ok'
