def test(run,kit):
 r=run({'dry_run':True,'skus':['invalid']},kit)
 assert r.get('fresh_total') is not None and isinstance(r.get('skipped'),list)
