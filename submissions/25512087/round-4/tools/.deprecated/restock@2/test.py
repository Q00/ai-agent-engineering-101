def test(run,kit):
    r=run({'items':[]},kit)
    assert 'items' in r or 'error' in r
