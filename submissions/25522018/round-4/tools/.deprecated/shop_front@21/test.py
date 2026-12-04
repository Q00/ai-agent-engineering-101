def test(run,kit):
 import httpx
 old=httpx.get; state={'units':[],'fail':False}
 class R:
  def __init__(self,x,fail=False): self.x=x; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError()
  def json(self): return self.x
 def get(url,**kw):
  if state['fail']: return R({},True)
  if url.endswith('/api/catalog'): return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'쌀'}])
  assert kw['headers']['authorization'].startswith('Bearer '); return R({'units':state['units']})
 httpx.get=get
 try:
  r=run({'text':'Apple 1 unit'},kit); assert r['data']['items'][0]['available_units']==0
  assert run({'text':'쌀 2개'},kit)['data']['requested_quantity']==2
  assert 'data' not in run({'text':'Apple','data':{'quantity':True}},kit)
  state['units']=[{'unit':'u1','sku':'A1'}]; assert 'unverified' in run({'text':'Apple 1 unit'},kit)['reply']
  state['fail']=True; assert 'data' not in run({'text':'Apple 1 unit'},kit)
 finally: httpx.get=old
