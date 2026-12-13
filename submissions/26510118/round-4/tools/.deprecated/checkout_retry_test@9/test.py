def test(run,k):
 x=run({},k);assert all(x[v] for v in ('explicit_retry','signature_error_same','signature_error_no_item','other_without_jwt','paid_deferred','missing_without_jwt','expired_without_jwt')) and x['sign_count']==1,x
 y=run({'op':'competition'},k);assert y['baseline_pass'] and y['split']['consult']!=y['split']['forum'] and y['shared_price_pass'] and y['existing_lock_pass'] and y['boundary_pass'],y
 z=run({'op':'expiry'},k);assert z['single']['retry_blocked'] and z['multiple']['retry_blocked'] and z['single']['pruned']==z['multiple']['pruned']==1 and not z['deploy_ready'],z
 q=run({'op':'samsung_298'},k);assert q['parse_stubbed'] and q['target_absent']['no_invoice'] and q['positive_control']['expected_target_invoice'] and not q['actual_words']['wrong_model'] and not q['deploy_ready'],q
