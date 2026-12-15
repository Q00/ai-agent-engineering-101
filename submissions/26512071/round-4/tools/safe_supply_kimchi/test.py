def test(run,kit):
 import os,httpx
 p='evaluation/sales-readiness/kimchi-fixtures/kimchi_supply_intent.json';t='evaluation/sales-readiness/kimchi-fixtures/kimchi_supply_intent.json.tmp';g=run.__globals__;g['STATE']=p;g['TMP']=t
 for x in (p,t):
  try:os.remove(x)
  except FileNotFoundError:pass
 class R:
  def __init__(s,c,x):s.status_code=c;s.x=x
  def json(s):return s.x
 class K:
  market='x'
  def token(s,r):return 't'
  def pay(s,*a,**k):s.n+=1;return '0x'+'a'*64
 k=K();k.n=0
 q={'quote':'q','total':10,'goods':8,'storage':2,'pay':{'wei':'10000000000000000','to':'0x'+'1'*40,'data':'0x12'},'units':[{'sku':'G02f9f99c','kind':'food','expires_at':4102444800}]}
 old=(httpx.get,httpx.post)
 def get(u,**z):return R(200,{'credit_wei':10**15}) if u.endswith('/api/chain') else R(200,{'units':[{'sku':'G02f9f99c'}]}) if k.n else R(200,{'units':[]})
 def post(u,**z):return R(402,q) if z.get('json',{}).get('qty')==1 else R(200,{'confirmed':True})
 httpx.get,httpx.post=get,post
 try:
  a={'sku':'G02f9f99c','qty':1,'execute':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20,'go':True};r=run(a,k);assert r.get('ok') and k.n==1
 finally:httpx.get,httpx.post=old