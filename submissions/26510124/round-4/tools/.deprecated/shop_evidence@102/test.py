def test(run,kit):
    r=run({'refresh':True},kit)
    assert r['status']=='ok'
    assert isinstance(r['errors'],list)
    assert isinstance(r['units'],int) and isinstance(r['catalog'],int)
    assert isinstance(r['observed_at'],int)
