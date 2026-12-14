def test(run,kit):
 r=run({'dry_run':True},kit)
 assert r.get('ok') is True and r.get('dry_run') is True
 assert isinstance(r.get('candidates'),list) and r.get('purchases')==[]
