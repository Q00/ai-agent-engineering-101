def test(run,k):
 for c in (False,True):
  r=run({'op':'preserve_v16','candidate':c},k)
  assert r['ok'],r
 a=run({'op':'fridge_alternatives','candidate':True,'catalog':True},k)
 assert a['regression_pass'],a
 b=run({'op':'spec_1_to_6'},k)
 c=run({'op':'spec_1_to_6','candidate':True},k)
 assert set(b['results'])==set(c['results'])==set('123456') and b['results']==c['results'],(b,c)
 assert b['deploy_ready'] is False and c['deploy_ready'] is False
 return {'ok':True,'baseline':b,'candidate':c}
