def test(run,kit):
    r=run({'raw_chars':2000,'refresh':True},kit)
    assert isinstance(r,dict)
    assert 'errors' in r and 'catalog_count' in r and 'unit_count' in r
    assert isinstance(r['errors'],list)
