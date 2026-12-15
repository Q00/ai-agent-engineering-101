import os,json

def test(run,kit):
 for p in ('checkout_state_v3.json','checkout_state_v3.json.tmp'):
  try: os.remove(p)
  except FileNotFoundError: pass
 class R:
  def __init__(self,x): self.x=x
  def json(self): return self.x
 oldg=run.__globals__['httpx'].get; oldt=kit.sign_jwt
 calls=[]; signs=[]
 def fake(url,**kw):
  calls.append(url)
  if url.endswith('/api/inventory'): return R({'units':[{'unit':'U1','sku':'SKU1','name':'x','kind':'k','cost':10,'grade':'B','expires_at':9999999999,'cert':'C1'}]})
  return R([{'sku':'SKU1','list_price':100}])
 run.__globals__['httpx'].get=fake; kit.sign_jwt=lambda p,r:(signs.append(p) or 'JWT1')
 try:
  a=run({'data':{'sku':'SKU1'},'text':'','task_id':'T1'},kit); assert a['state']=='completed' and a['data']['checkout_jwt']=='JWT1' and len(signs)==1
  b=run({'data':{'sku':'SKU1'},'text':'','task_id':'T1'},kit); assert b['state']=='completed' and len(signs)==1
  c=run({'data':{'sku':'SKU1'},'text':'','task_id':'T2'},kit); assert c['state']=='rejected' and c['reason']=='unit_reserved' and len(signs)==1
 finally:
  run.__globals__['httpx'].get=oldg; kit.sign_jwt=oldt
  for p in ('checkout_state_v3.json','checkout_state_v3.json.tmp'):
   try: os.remove(p)
   except FileNotFoundError: pass
