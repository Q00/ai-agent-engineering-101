def test(run,kit):
 import httpx,time
 old=httpx.get
 state={'units':[{'unit':'u1','sku':'A1','kind':'food','expires_at':time.time()+3600},{'unit':'old','sku':'A1','kind':'food','expires_at':time.time()-1},{'unit':'g','sku':'B2','kind':'goods','expires_at':None}]}
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'햅쌀 5kg'},{'sku':'B2','name':'Apple'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':state['units']})
 httpx.get=get
 try:
  assert run({'text':'햅쌀 5kg 1개'},kit)['data']['items'][0]['available_units']==1
  assert run({'text':'Apple 1 unit'},kit)['data']['items'][0]['available_units']==1
  assert 'data' not in run({'data':{'sku':'A1','quantity':True}},kit)
  r=run({'data':{'acceptable':['A1','B2'],'quantity':2}},kit);assert len(r['data']['items'])==2 and r['data']['items'][0]['available_units']==1
  state['units'].append(state['units'][0]);assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  state['units']=[{'unit':'x','sku':'A1','kind':'food','expires_at':None}];assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  def fail(*a,**kw):raise RuntimeError('offline')
  httpx.get=fail;assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
 finally:httpx.get=old
