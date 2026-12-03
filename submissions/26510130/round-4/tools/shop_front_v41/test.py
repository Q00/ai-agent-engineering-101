def test(run,kit):
    r=run({},object())
    assert isinstance(r,dict)
    assert 'reply' in r or 'state' in r
