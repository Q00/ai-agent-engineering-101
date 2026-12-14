def test(run,kit):
 r=run({'dry_run':True,'skus':['definitely-not-a-real-sku']},kit)
 assert isinstance(r,dict) and 'allowed_candidates' in r
 assert 'definitely-not-a-real-sku' in r['rejected_out_of_scope_explicit']
 assert len(r['allowed_candidates'])<=6