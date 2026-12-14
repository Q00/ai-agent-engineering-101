def test(run,kit):
    x=run({},kit)
    assert 'summary' in x
    assert 'hours' in x
