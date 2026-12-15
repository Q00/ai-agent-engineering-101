def test(run,k):
 v=run({'op':'archive_retry_v22'},k)
 assert v['ok'] and not v['written'] and v['sha256']==run({'op':'fingerprint','tool':'checkout_retry_test'},k)['sha256']
 v=run({'op':'search','file':'tools/checkout_retry_test/logic.py','q':'^def ','regex':True,'limit':1,'context':0},k)
 assert v['matches'] and v['next_after']
 w=run({'op':'search','file':'tools/checkout_retry_test/logic.py','q':'^def ','regex':True,'limit':1,'context':0,'after':v['next_after']},k)
 assert w['matches'][0]['line']>v['matches'][0]['line']
 assert run({'tool':'shop_response','part':'test','archive':16},k)['sha256'].startswith('af81e74b')
 for a in ({'op':'search','file':'data/policy.json','q':'a'},{'part':'logic','offset':-1}):
  try:run(a,k)
  except ValueError:pass
  else:raise AssertionError('invalid argument accepted')
 return {'ok':True,'archive':'v22 pins verified; no sandbox write','search':'cursor and path guard'}
