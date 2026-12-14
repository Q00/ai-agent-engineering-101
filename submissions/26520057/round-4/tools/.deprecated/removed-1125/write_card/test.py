def test(run, kit):
    r=run({'items':[],'warranty':0},kit)
    assert r.get('written') is True
