def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok' and isinstance(r['errors'],list)
 assert isinstance(r['units'],int) and isinstance(r['catalog'],int)
