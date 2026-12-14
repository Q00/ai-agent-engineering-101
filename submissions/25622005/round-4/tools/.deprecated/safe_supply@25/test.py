def test(run,kit):
 r=run({'dry_run':True,'skus':['invalid']},kit)
 assert r.get('dry_run') is True and 'candidates' in r and isinstance(r.get('skipped'),list),r
 assert r.get('fresh_total',0)>=0
