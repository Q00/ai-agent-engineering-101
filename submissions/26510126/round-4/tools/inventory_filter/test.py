def test(run,kit):
    r=run({'tokens':['사과']},kit)
    assert 'units' in r
