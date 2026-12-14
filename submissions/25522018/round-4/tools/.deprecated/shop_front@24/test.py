def test(run,kit):
 import httpx
 old=httpx.get; state={'units':[],'fail':False}
 class R:
  def __init__(self,obj,fail=False): self.obj=obj; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('http')
  def json(self): return self.obj
 def get(url,**kw):
  if state['fail']: return R({},True)
  if url.endswith('/api/catalog'): return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Rice'}])
  assert kw['headers']['authorization'].startswith('Bearer '); return R({'units':state['units']})
 httpx.get=get
 try:
  r=run({'text':'Apple 1 unit'},kit); assert r['data']['items'][0]['sku']=='A1'
  state['units']=[{'unit':'u1','sku':'A1'}]; r=run({'text':'Apple 1 unit'},kit); assert 'Reservation status' in r['reply']
  r=run({'text':'Apple 0 units'},kit); assert 'positive' in r['reply']
  state['fail']=True; r=run({'text':'Apple 1 unit'},kit); assert 'unavailable' in r['reply']
 finally: httpx.get=old
