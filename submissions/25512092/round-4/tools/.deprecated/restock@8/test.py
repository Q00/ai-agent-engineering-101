def test(run,kit):
 r=run({'dry_run':True},kit)
 assert isinstance(r,dict) and 'purchases' in r
 assert r.get('total_estimated',0)<=300000