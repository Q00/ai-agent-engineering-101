def test(run,kit):
 r=run({'dry_run':True,'skus':['invalid']},kit)
 assert 'candidates' in r and 'skipped' in r and isinstance(r['skipped'],list)
 assert r.get('fresh_total',0)>=0