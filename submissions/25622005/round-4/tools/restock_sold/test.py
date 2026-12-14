def test(run,kit):
 r=run({},kit)
 assert r.get('ok') and r.get('dry_run') is False
 r=run({'dry_run':True},kit)
 assert r.get('ok') and r.get('dry_run') is True
 assert r.get('candidates') and r['candidates'][0]['sku']=='Gtest'
 r=run({'dry_run':False},kit)
 assert r.get('ok') and r.get('dry_run') is False
