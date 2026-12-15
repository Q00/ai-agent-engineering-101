def test(run,k):
 x=run({},k)
 assert x['explicit_retry'] and x['other_without_jwt'] and x['paid_deferred'] and x['missing_without_jwt'] and x['one_signature'],x
 return x