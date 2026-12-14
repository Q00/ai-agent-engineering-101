def test(run,kit):
 import httpx,time,sys
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 old=httpx.get
 def get(url,**kw):
  assert kw['timeout']==6
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Bread'}])
  assert kw['headers']['authorization'].startswith('Bearer ')
  return R({'units':[{'unit':'u1','sku':'A1','kind':'goods'},{'unit':'old','sku':'A1','kind':'goods','expires_at':time.time()-1}]})
 httpx.get=get
 try:
  x=run({'text':'A1 1개'},kit);assert x['data']['items'][0]['available_units']==1
  assert 'utf' in sys.__stdout__.encoding.lower()
  assert run({'text':'A1 2개'},kit)['data']['items'][0]['available_units']==1
  assert 'data' not in run({'data':{'sku':'A1','quantity':True}},kit)
  assert run({'publish':True},kit)['published'] is True
 finally:httpx.get=old
