def test(run,kit):
 import os,httpx
 g=run.__globals__;root='evaluation/sales-readiness/kimchi-fixtures';os.makedirs(root,exist_ok=True);g['STATE']=root+'/kimchi_supply_intent.json';g['TMP']=root+'/kimchi_supply_intent.json.tmp'
 for p in (g['STATE'],g['TMP']):
  try:os.remove(p)
  except FileNotFoundError:pass
 class R:
  def __init__(s,c,x):s.status_code=c;s.x=x
  def json(s):return s.x
 q={'quote':'Q-k','total':10,'pay':{'wei':'10000000000000000','to':'0x'+'1'*40,'data':'0x12'},'units':[{'sku':'G02f9f99c','kind':'food','expires_at':9999999999}]};n={'q':0,'pay':0}
 def get(u,**z):
  if u.endswith('/api/chain'):return R(200,{'credit_wei':10**15})
  return R(200,{'units':[{'sku':'G0026722f'},{'sku':'G02f9f99c','kind':'food','expires_at':9999999999}]}) if n['pay'] else R(200,{'units':[{'sku':'G0026722f'}]})
 def post(u,**z):
  n['q']+=1
  if n['q']==1:return R(402,q)
  assert z.get('json')=={'quote':'Q-k','tx_hash':'0x'+'a'*64};return R(200,{'quote':'Q-k'})
 og,op,py=httpx.get,httpx.post,kit.pay;httpx.get,httpx.post=get,post;kit.pay=lambda *x,**y:(n.__setitem__('pay',n['pay']+1) or '0x'+'a'*64)
 try:
  z=run({'sku':'G02f9f99c','qty':1,'execute':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20,'go':True},kit);assert z.get('state')=='SETTLED',z;assert n['pay']==1
  z2=run({'sku':'G02f9f99c','qty':1,'execute':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20,'go':True},kit);assert z2.get('reason')=='already_reserved',z2
 finally:httpx.get,httpx.post,kit.pay=og,op,py