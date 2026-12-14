def test(run,kit):
 import httpx
 original=httpx.get
 class Response:
  def __init__(self,value,failed=False): self.value=value; self.failed=failed
  def raise_for_status(self):
   if self.failed: raise RuntimeError('http failure')
  def json(self): return self.value
 state={'failed':False}
 def get(url,**kwargs):
  if state['failed']: return Response({},True)
  if url.endswith('/api/catalog'): return Response([{'sku':'G0011e806','name':'Hangul item'}])
  assert kwargs['headers']['authorization'].startswith('Bearer ')
  return Response({'units':[]})
 httpx.get=get
 try:
  result=run({'text':'G0011e806 1 unit'},kit)
  assert result['data']['items'][0]['sku']=='G0011e806'
  assert all(ord(c)<128 for c in str(result))
  assert run({'text':'','data':{}},kit)['state']=='input_required'
  assert run({'text':'G0011e806','data':{'quantity':0}},kit)['state']=='input_required'
  state['failed']=True
  assert run({'text':'G0011e806 1 unit'},kit)['state']=='input_required'
 finally: httpx.get=original