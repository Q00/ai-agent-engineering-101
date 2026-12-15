def test(run,k):
 x=run({},k);assert x['explicit_retry'] and x['sign_count']==1
 y=run({'op':'competition'},k);assert y['baseline_pass'] and y['candidate_response_pass'] and y['existing_lock_pass'] and not y['candidate_forum_pass'] and not y['deploy_ready'],y
 return True
