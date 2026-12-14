def test(run,kit):
    assert 'same-family' in run({},kit)['mode']
