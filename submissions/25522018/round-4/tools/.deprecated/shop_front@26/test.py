def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def __init__(self,obj,fail=False): self.obj=obj; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('http')
  def json(self): return self.obj
 mode={'fail':False}
 def get(url,**kw):
  if mode['fail']: return R({},True)
  if url.endswith('/api/catalog'): return R([{'sku':'G0011e806','name':'Hangul item'}])
  assert kw['headers']['authorization'].startswith('Bearer '); return R({'units':[]})
 httpx.get=get
 try:
  r=run({'text':'G0011e806 1 unit'},kit); assert r['data']['items'][0]['sku']=='G0011e806'; assert all(ord(c)<128 for c in str(r))
  r=run({'text':'','data':{}},kit); assert r['state']=='input_required'
  r=run({'text':'G0011e806','data':{'quantity':0}},kit); assert r['state']=='input_required'
  mode['fail']=True; r=run({'text':'G0011e806 1 unit'},kit); assert r['state']=='input_required'
 finally: httpx.get=old
