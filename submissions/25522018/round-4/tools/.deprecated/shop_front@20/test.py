def test(run,kit):
 import httpx
 old=httpx.get;state={'units':[],'fail':False,'catalog':[{'sku':'A1','name':'Apple'},{'sku':'B2','name':'쌀'}]}
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):
   if state['fail']:raise RuntimeError('offline')
  def json(self):return self.x
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R(state['catalog'])
  assert url.endswith('/api/inventory') and kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':state['units']})
 httpx.get=get
 try:
  a=run({'text':'Apple 1 unit'},kit);assert a['data']['items'][0]['available_units']==0 and a['state']=='input_required'
  assert run({'text':'','data':{'sku':'A1','quantity':2}},kit)['data']['requested_quantity']==2
  assert run({'text':'쌀 1개'},kit)['data']['items'][0]['available_units']==0
  assert 'data' not in run({'text':'Apple 1 unit','data':[]},kit)
  assert 'data' not in run({'text':'Apple','data':{'quantity':True}},kit)
  assert 'data' not in run({'text':'Apple','data':{'quantity':1,'acceptable':[]}},kit)
  state['units']=[{'unit':'u1','sku':'A1'}];assert 'unverified' in run({'text':'Apple 1 unit'},kit)['reply']
  assert run({'text':'쌀 1개'},kit)['data']['items'][0]['available_units']==0
  state['units']=[{'unit':'u1','sku':'A1'},{'unit':'u1','sku':'A1'}];assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
  state['units']=[];state['catalog']=[{'sku':'A1','name':'Apple'},None];assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
  state['catalog']=[{'sku':'A1','name':'Apple'},{'sku':'a1','name':'Other'}];assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
  state['fail']=True;assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
 finally:httpx.get=old
