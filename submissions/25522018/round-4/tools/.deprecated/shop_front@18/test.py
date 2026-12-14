def test(run,kit):
 import httpx
 old=httpx.get
 state={'units':[],'fail':False}
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):
   if state['fail']:raise RuntimeError('offline')
  def json(self):return self.x
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'쌀'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':state['units']})
 httpx.get=get
 try:
  a=run({'text':'Apple 1 unit'},kit);assert a['data']['items'][0]['available_units']==0 and a['state']=='input_required'
  state['units']=[{'unit':'u1','sku':'A1','kind':'goods','expires_at':None}]
  a=run({'text':'Apple 1 unit'},kit);assert 'data' not in a and 'unverified' in a['reply']
  a=run({'text':'쌀 1개'},kit);assert a['data']['items'][0]['available_units']==0
  assert 'data' not in run({'text':'Apple','data':{'quantity':True}},kit)
  state['units']=[{'unit':'u1','sku':'A1'},{'unit':'u1','sku':'A1'}];assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
  state['fail']=True;assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
 finally:httpx.get=old
