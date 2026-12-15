def test(run,kit):
    x=run({},kit)
    assert 'name' in x
