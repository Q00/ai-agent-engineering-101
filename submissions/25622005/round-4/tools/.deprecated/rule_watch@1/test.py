def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict)
    assert 'status' in x and 'excerpt' in x
