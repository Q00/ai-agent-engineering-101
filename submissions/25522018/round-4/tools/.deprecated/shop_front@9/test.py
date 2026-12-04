def test(run,kit):
 import httpx,time,datetime,json
 class R:
  def __init__(self,v): self.v=v
  def raise_for_status(self): pass
  def json(self): return self.v
 old=httpx.get; state={'units':[{'unit':'live','sku':'A1','kind':'food','expires_at':datetime.datetime.fromtimestamp(time.time()+1000,datetime.timezone.utc).isoformat()},{'unit':'old','sku':'A1','kind':'food','expires_at':time.time()-1}]}
 def get(url,**kw):
  assert kw['timeout']==6
  if url.endswith('/api/catalog'): return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Bread'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':state['units']})
 httpx.get=get
 try:
  x=run({'text':'A1 1개','data':{}},kit); assert x['data']['items'][0]['available_units']==1
  assert json.dumps(x,ensure_ascii=False).encode('utf-8')
  assert run({'text':'A1 2개'},kit)['data']['items'][0]['available_units']==1
  assert 'data' not in run({'data':{'sku':'A1','quantity':True}},kit)
  state['units']=[{'unit':'x','sku':'A1','kind':'goods'},{'unit':'x','sku':'A1','kind':'goods'}]
  assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  state['units']=[{'unit':'x','sku':'A1','kind':'food','expires_at':'nan'}]
  assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  def offline(*a,**kw): raise httpx.ReadTimeout('offline')
  httpx.get=offline
  assert 'data' not in run({'data':{'sku':'A1','quantity':1}},kit)
  assert run({'publish':True},kit)['published']
 finally: httpx.get=old
