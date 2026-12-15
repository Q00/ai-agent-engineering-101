def test(run,kit):
    r=run({'dry_run':True},kit)
    assert isinstance(r,dict)
    assert 'balance' in r
    assert 'alert' in r
