def test(run,kit):
 r=run({'raw_chars':1000},kit)
 assert isinstance(r,dict)
 assert 'errors' in r and 'catalog_count' in r and 'unit_count' in r
 assert r['catalog_count']>=0 and r['unit_count']>=0
