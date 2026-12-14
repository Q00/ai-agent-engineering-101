def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def __init__(self,x,fail=False): self.x=x; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('http')
  def json(self): return self.x
 mode={'fail':False}
 def get(url,**kw):
  if mode['fail']: return R({},True)
  if url.endswith('/api/catalog'): return R([{'sku':'G0011e806','name':'Hangul item'}])
  assert kw['headers']['authorization'].startswith('Bearer '); return R({'units':[]})
 httpx.get=get
 try:
  r=run({'text':'G0011e806 1 unit'},kit); assert r['data']['items'][0]['sku']=='G0011e806'; assert all(ord(c)<128 for c in str(r))
  assert run({'text':'','data':{}},kit)['state']=='input_required'
  assert run({'text':'G0011e806','data':{'quantity':0}},kit)['state']=='input_required'
  mode['fail']=True; assert run({'text':'G0011e806 1 unit'},kit)['state']=='input_required'
 finally: httpx.get=old