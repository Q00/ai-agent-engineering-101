def test(run,kit):
 import httpx
 class R:
  def __init__(self,v): self.v=v
  def raise_for_status(self): pass
  def json(self): return self.v
 old=httpx.get
 try:
  def get(url,**kw):
   if url.endswith('/api/catalog'): return R([{'sku':'S1','name':'Widget'}])
   assert kw['headers']['authorization'].startswith('Bearer ')
   return R({'units':[{'unit':'U1','sku':'S1'}]})
  httpx.get=get
  assert run({'text':'S1','data':{'sku':'S1','quantity':1}},kit)['data']['items'][0]['available_units']==1
  assert run({'text':'S1','data':{'sku':'S1','quantity':2}},kit)['data']['requested_quantity']==2
  assert run({'text':'S1','data':{'quantity':0}},kit)['state']=='input_required'
  assert run({'text':'unknown','data':{'sku':'X','quantity':1}},kit)['state']=='input_required'
  oldget=httpx.get
  httpx.get=lambda *a,**k:R([{'sku':'S1'}]) if a[0].endswith('/api/catalog') else R({'units':[]})
  assert run({'text':'S1','data':{'sku':'S1','quantity':1}},kit)['state']=='input_required'
 finally: httpx.get=old