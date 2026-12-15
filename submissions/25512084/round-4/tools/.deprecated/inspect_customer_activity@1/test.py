def test(run, kit):
    x=run({'limit':3},kit)
    assert isinstance(x,dict) and 'count' in x
