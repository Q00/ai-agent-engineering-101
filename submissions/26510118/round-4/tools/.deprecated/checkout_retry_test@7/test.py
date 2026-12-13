def test(run,k):
 x=run({},k);assert all(x[v] for v in ('explicit_retry','signature_error_same','signature_error_no_item','other_without_jwt','paid_deferred','missing_without_jwt','expired_without_jwt')) and x['sign_count']==1,x
 y=run({'op':'competition'},k);assert y['baseline_pass'] and y['split']['consult']!=y['split']['forum'] and y['shared_price_pass'] and y['existing_lock_pass'] and y['boundary_pass'] and not y['deploy_ready'],y
 return True
