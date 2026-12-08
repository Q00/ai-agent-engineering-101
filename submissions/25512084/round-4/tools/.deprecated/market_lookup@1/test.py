def test(run,kit):
    r=run({'items':['shops']},kit)
    assert isinstance(r,dict)
    r=run({},kit)
    assert 'raw_keys' in r
