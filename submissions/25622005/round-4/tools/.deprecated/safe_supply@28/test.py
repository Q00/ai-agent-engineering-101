def test(run,kit):
 r=run({'dry_run':True,'skus':['invalid']},kit)
 assert r.get('fresh_total') is not None and isinstance(r.get('skipped'),list)
 assert r.get('limits',{}).get('qty')==40 and r.get('limits',{}).get('per_sku')==3
