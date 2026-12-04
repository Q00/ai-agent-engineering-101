def test(run,kit):
 import httpx
 old=httpx.get; state={'units':[],'fail':False}
 class Resp:
  def __init__(self,obj,fail=False): self.obj=obj; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('http')
  def json(self): return self.obj
 def get(url,**kw):
  if state['fail']: return Resp({},True)
  if url.endswith('/api/catalog'): return Resp([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'쌀'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return Resp({'units':state['units']})
 httpx.get=get
 try:
  r=run({'text':'Apple 1 unit'},kit); assert r['state']=='input_required' and r['data']['items'][0]['available_units']==0
  r=run({'text':'쌀 2개'},kit); assert r['data']['requested_quantity']==2
  assert 'data' not in run({'text':'Apple','data':{'quantity':True}},kit)
  assert 'data' not in run({'text':'Apple','data':{'quantity':0}},kit)
  state['units']=[{'unit':'u1','sku':'A1'}]; assert 'unverified' in run({'text':'Apple 1 unit'},kit)['reply']
  state['fail']=True; assert 'data' not in run({'text':'Apple 1 unit'},kit)
  assert run({'text':'anything','data':{'quantity':1,'acceptable':['ZZ']}},kit)['state']=='input_required'
 finally: httpx.get=old
