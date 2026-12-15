def test(run,kit):
    r=run({},kit)
    assert isinstance(r['results'],list)
