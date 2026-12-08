def test(run,kit):
    x=run({},kit)
    assert isinstance(x,dict) and 'wholesale' in x
