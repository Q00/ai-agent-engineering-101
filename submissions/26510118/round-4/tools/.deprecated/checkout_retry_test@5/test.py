def test(run,kit):
 x=run({},kit);assert x['ok'] and x['explicit_retry'] and x['sign_count']==1,x
 x=run({'op':'competition'},kit);assert x['ok'] and len(x['cases'])==23,x
