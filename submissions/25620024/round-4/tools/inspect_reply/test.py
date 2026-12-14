def test(run, kit):
    r=run({'start':1,'size':2},kit)
    assert 'lines' in r
