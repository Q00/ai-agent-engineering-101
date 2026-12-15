def test(run,kit):
 r=run({'dry_run':True},kit)
 assert isinstance(r,dict) and 'balance' in r and 'alert_due' in r
 assert r.get('dry_run') is True
