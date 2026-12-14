def test(run,kit):
 r=run({'dry_run':True,'skus':['definitely-not-a-real-sku']},kit)
 assert isinstance(r,dict)
 assert 'allowed_candidates' in r
 assert 'rejected_out_of_scope_explicit' in r
 assert 'definitely-not-a-real-sku' in r['rejected_out_of_scope_explicit']
