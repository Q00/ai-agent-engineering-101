def test(run,kit):
 r=run({'live_only':True},kit)
 assert 'live' in r['counts'] and r['total']>=0 and not r['errors']
