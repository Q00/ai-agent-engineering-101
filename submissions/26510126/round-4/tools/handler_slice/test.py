def test(run,kit):
    r=run({'start':0,'end':10},kit)
    assert 'text' in r
