import os

def test(run,kit):
 root=os.path.join('evaluation','sales-readiness','checkout-fixture-v4'); os.makedirs(root,exist_ok=True)
 for fn in ('checkout_state_v3.json','checkout_state_v3.json.tmp','checkout_state_v3.lock'):
  try: os.unlink(os.path.join(root,fn))
  except FileNotFoundError: pass
 old=os.getcwd(); os.chdir(root)
 class R:
  status_code=200
  def __init__(self,x): self.x=x
  def json(self): return self.x
 oldg=run.__globals__['httpx'].get; olds=kit.sign_jwt; n=[0]
 def fake(url,**kw):
  if url.endswith('/api/inventory'): return R({'units':[{'unit':'U1','sku':'G0026722f','grade':'B','expires_at':9999999999,'cert':'C1'}]})
  return R([{'sku':'G0026722f','list_price':100}])
 run.__globals__['httpx'].get=fake; kit.sign_jwt=lambda p,r:(n.__setitem__(0,n[0]+1) or 'JWT1')
 try:
  a=run({'data':{'price':100,'grade':'B'},'text':'G0026722f','task_id':'T1'},kit); assert a.get('state')=='completed',a
  b=run({'data':{'sku':'G0026722f'},'task_id':'T1'},kit); assert b.get('state')=='completed' and n[0]==1,b
  c=run({'data':{'sku':'G0026722f','price':101},'task_id':'T1'},kit); assert c.get('reason')=='price_mismatch' and n[0]==1,c
  d=run({'data':{'sku':'G0026722f','claim':'A'},'task_id':'T1'},kit); assert d.get('reason')=='claim_mismatch' and n[0]==1,d
  e=run({'data':{'sku':'G0026722f'},'task_id':'T2'},kit); assert e.get('reason')=='unit_reserved',e
 finally:
  run.__globals__['httpx'].get=oldg; kit.sign_jwt=olds; os.chdir(old)
