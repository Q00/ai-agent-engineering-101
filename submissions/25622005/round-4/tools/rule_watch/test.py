def test(run, kit):
    x=run({},kit)
    assert x['status']==200
    assert 'Agent Market' in x['excerpt']
    assert isinstance(x['patches'],list)
