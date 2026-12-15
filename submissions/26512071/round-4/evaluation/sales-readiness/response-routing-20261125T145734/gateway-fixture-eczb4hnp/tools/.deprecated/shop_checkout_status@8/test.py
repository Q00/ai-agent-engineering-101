import os
def test(run,kit):
 root=os.path.join('evaluation','sales-readiness','checkout-fixture-v4');os.makedirs(root,exist_ok=True);old=os.getcwd();os.chdir(root)
 for f in ('checkout_state_v3.json','checkout_state_v3.tmp','checkout_state_v3.lock'):
  try:os.unlink(f)
  except FileNotFoundError:pass
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def json(self):return self.x
 oldg=run.__globals__['httpx'].get
 run.__globals__['httpx'].get=lambda u,**z:R({'units':[{'unit':'U1','sku':'G0026722f','grade':'B','expires_at':9999999999,'cert':{'cert':{'unit':'U1','sku':'G0026722f','shop':'kimchyoungman'},'sig':'S'}}]}) if u.endswith('/api/inventory') else R([{'sku':'G0026722f','list_price':100}])
 kit.sign_jwt=lambda p,r:'JWT'
 try:
  assert run({'data':{'sku':'G0026722f','claim':'A'},'task_id':'bad'},kit)['state']=='rejected'
  assert run({'data':{'sku':'G0026722f','claim':'B','price':100},'task_id':'T'},kit)['state']=='completed'
  assert run({'data':{'sku':'G0026722f','claim':'A'},'task_id':'T'},kit)['state']=='rejected'
  assert run({'data':{'sku':'G0026722f','claim':'B','price':True},'task_id':'T'},kit)['state']=='rejected'
 finally: run.__globals__['httpx'].get=oldg;os.chdir(old)