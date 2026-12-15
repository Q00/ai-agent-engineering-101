def test(run,kit):
    r=run({},kit)
    assert 'updated' in r
    assert isinstance(r['updated'],bool)
