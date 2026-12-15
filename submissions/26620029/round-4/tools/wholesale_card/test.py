def test(run,kit):
    r=run({},kit)
    assert 'status' in r
    return 'ok'
