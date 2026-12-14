def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 assert 'errors' in r
 assert isinstance(r['units'],int) and isinstance(r['catalog'],int)
