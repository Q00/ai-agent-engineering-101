def test(run,kit):
 import httpx
 class R:
  def __init__(self,v,fail=False): self.v=v; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('failure')
  def json(self): return self.v
 old=httpx.get
 def good(url,**kw):
  if url.endswith('/api/catalog'): return R([{'sku':'G0011e806','name':'Hangul item'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':[]})
 try:
  httpx.get=good
  r=run({'text':'G0011e806 1 unit','data':{'sku':'G0011e806'}},kit); assert r['state']=='input_required' and r['data']['items'][0]['available_units']==0
  assert run({'text':'','data':{}},kit)['state']=='input_required'
  assert run({'text':'G0011e806','data':{'quantity':0}},kit)['state']=='input_required'
  assert run({'text':'x','data':[]},kit)['state']=='input_required'
  def bad(url,**kw): return R({},True)
  httpx.get=bad
  assert run({'text':'G0011e806 1 unit','data':{'sku':'G0011e806'}},kit)['state']=='input_required'
  assert run({'publish':True},kit)['published'] is True
 finally: httpx.get=old