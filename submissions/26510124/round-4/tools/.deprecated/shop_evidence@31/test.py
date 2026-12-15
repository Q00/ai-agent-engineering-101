def test(run,kit):
    r=run({'raw_chars':1000},kit)
    assert isinstance(r,dict) and 'errors' in r
    assert r.get('catalog_count',0)>=0
