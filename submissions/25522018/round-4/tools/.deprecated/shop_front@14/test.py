def test(run,kit):
 import httpx,time,datetime
 old=httpx.get
 state={'units':[{'unit':'u1','sku':'A1','kind':'food','expires_at':time.time()+3600},{'unit':'old','sku':'A1','kind':'food','expires_at':time.time()-1}]}
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 def get(url,**kw):
  assert kw['timeout']==6
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'햅쌀 5kg'},{'sku':'B2','name':'Apple'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':state['units']})
 httpx.get=get
 try:
  x=run({'text':'햅쌀 5kg 1개'},kit);assert x['data']['items'][0]['available_units']==1 and '확정' in x['reply']
  assert run({'text':'Apple 1 unit'},kit)['data']['items'][0]['available_units']==0
  assert run({'data':{'sku':'A1','quantity':2}},kit)['data']['items'][0]['available_units']==1
  assert 'data' not in run({'data':{'sku':'A1','quantity':True}},kit)
  assert 'data' not in run({'text':'unknown 1 unit'},kit)
  assert run({'data':{'acceptable':['A1','B2'],'quantity':1}},kit)['data']['items'][0]['sku']=='A1'
  state['units']=[{'unit':'u','sku':'A1','kind':'food','expires_at':'2099-01-01T00:00:00'}]
  assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  state['units'][0]['expires_at']='2099-01-01T00:00:00Z';assert run({'data':{'sku':'A1','quantity':1}},kit)['data']['items'][0]['available_units']==1
  state['units']*=2;assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  def fail(*a,**kw):raise RuntimeError('offline')
  httpx.get=fail;assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
 finally:httpx.get=old
