def test(run,kit):
 r=run({'dry_run':True},kit)
 assert r.get('ok') and r.get('dry_run') and not r.get('purchases')
