def test(run,kit):
 r=run({'refresh':True,'raw_chars':1000},kit)
 assert isinstance(r,dict) and isinstance(r.get('errors'),list)
 assert isinstance(r.get('catalog_count'),int) and isinstance(r.get('unit_count'),int)
 assert r.get('ok') is False
