def test(run,kit):
 import httpx,time,json
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 old=httpx.get
 def get(url,**kw):
  assert kw['timeout']==6
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'햅쌀 5kg'},{'sku':'B2','name':'Apple'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':[{'unit':'u1','sku':'A1','kind':'goods'},{'unit':'old','sku':'A1','kind':'goods','expires_at':time.time()-1}]})
 httpx.get=get
 try:
  x=run({'text':'햅쌀 5kg 1개'},kit);assert x['data']['items'][0]['sku']=='A1' and x['data']['items'][0]['available_units']==1 and '재고' in x['reply']
  x=run({'text':'Apple 1 unit'},kit);assert x['data']['items'][0]['available_units']==0 and 'stock' in x['reply']
  assert run({'text':'햅쌀 5kg 2개'},kit)['data']['items'][0]['available_units']==1
  assert 'data' not in run({'data':{'sku':'A1','quantity':True}},kit)
  assert run({'data':{'product':'햅쌀 5kg','quantity':1}},kit)['data']['items'][0]['sku']=='A1'
  assert run({'publish':True},kit)['published'] is True
  assert '재고' in json.load(open('card.json',encoding='utf-8'))['description']
  def fail(*a,**k):raise RuntimeError()
  httpx.get=fail
  assert 'unavailable' in run({'text':'Apple 1 unit'},kit)['reply']
 finally:httpx.get=old
