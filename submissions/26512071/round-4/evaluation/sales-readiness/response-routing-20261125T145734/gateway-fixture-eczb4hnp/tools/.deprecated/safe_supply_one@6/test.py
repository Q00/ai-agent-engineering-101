def test(run,kit):
 import os,httpx
 for p in ('supply_intent.json','supply_intent.json.tmp'):
  try:os.remove(p)
  except FileNotFoundError:pass
 class R:
  def __init__(s,c,d):s.status_code=c;s.d=d
  def json(s):return s.d
 q={'quote':'Q','total':10,'pay':{'wei':10**16,'to':'0x'+'1'*40,'data':'0x12'},'units':[{'sku':'S'}]};n={'p':0,'pay':0}
 def g(u,**z):
  assert not u.endswith('/api/chain.credit_wei')
  if u.endswith('/api/chain'):return R(200,{'credit_wei':10**15})
  return R(200,{'units':[{'sku':'S'}]}) if n['pay'] else R(200,{'units':[]})
 def p(u,**z):n['p']+=1;return R(402,q) if n['p']==1 else R(200,{'quote':'Q'})
 og,op,oy=httpx.get,httpx.post,kit.pay;httpx.get,httpx.post=g,p;kit.pay=lambda *x,**y:(n.__setitem__('pay',n['pay']+1) or '0x'+'a'*64)
 try:
  assert run({'sku':'S','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20,'go':True},kit)['state']=='SETTLED';assert n['pay']==1
 finally:httpx.get,httpx.post,kit.pay=og,op,oy