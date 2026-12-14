def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict) and 'matches' in x and 'count' in x
