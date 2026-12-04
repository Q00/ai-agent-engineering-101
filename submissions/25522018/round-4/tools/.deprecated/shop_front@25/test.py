def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def __init__(self,obj,fail=False): self.obj=obj; self.fail=fail
  def raise_for_status(self):
   if self.fail: raise RuntimeError('http')
  def json(self): return self.obj
 def get(url,**kw):
  if url.endswith('/api/catalog'): return R([{'sku':'G0011e806','name':'한글 상품'}])
  assert kw['headers']['authorization'].startswith('Bearer '); return R({'units':[]})
 httpx.get=get
 try:
  r=run({'text':'G0011e806 1 unit'},kit); assert r['data']['items'][0]['sku']=='G0011e806'; assert all(ord(c)<128 for c in str(r))
 finally: httpx.get=old
