def test(run,kit):
 import os,tempfile
 with tempfile.TemporaryDirectory() as d:
  g=run.__globals__;g['STATE']=d+'/i.json';g['TMP']=d+'/t.json'
  class R:
   def __init__(s,c,x):s.status_code=c;s.x=x
   def json(s):return s.x
  base={'quote':'q','total':10,'goods':8,'storage':2,'pay':{'wei':'10000000000000000','to':'0x'+'1'*40,'data':'0x12'},'units':[{'sku':'G02f9f99c','kind':'food','expires_at':9999999999}]}
  class K:
   market='x'
   def token(s,r):return 't'
   def pay(s,*a,**k):s.p+=1;return '0x'+'a'*64
  k=K();k.p=0
  import httpx
  old=(httpx.get,httpx.post)
  def get(u,**z):return R(200,{'credit_wei':10**15}) if u.endswith('/api/chain') else R(200,{'units':[]})
  def post(u,**z):return R(402,base) if not k.p else R(200,{})
  httpx.get,httpx.post=get,post
  try:
   assert run({'sku':'G02f9f99c','qty':True},k)['reason']=='invalid_args'
   assert run({'sku':'G02f9f99c','qty':1.0},k)['reason']=='invalid_args'
   q=dict(base);q['units']=[dict(base['units'][0],expires_at=0)];httpx.post=lambda *a,**z:R(402,q);k.p=0
   assert run({'sku':'G02f9f99c','qty':1,'execute':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20,'go':True},k)['reason']=='expired_or_malformed_food'
   q=dict(base,goods=7);httpx.post=lambda *a,**z:R(402,q);k.p=0
   assert run({'sku':'G02f9f99c','qty':1,'execute':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20,'go':True},k)['reason']=='total_mismatch'
  finally:httpx.get,httpx.post=old