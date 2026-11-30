def test(run,kit):
 r=run({'live_only':True},kit); assert r['total']>0 and 'live' in r['counts']