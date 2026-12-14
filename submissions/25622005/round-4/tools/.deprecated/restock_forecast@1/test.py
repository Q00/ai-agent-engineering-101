def test(run,kit):
 r=run({'dry_run':True},kit)
 assert r.get('ok') and r.get('dry_run') is True
 assert r.get('candidates') and r['candidates'][0]['sku']=='Gtest'
