def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict) and 'result' in x
    assert len(x['result'])==6
