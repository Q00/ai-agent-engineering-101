def test(run,kit):
 import httpx,time
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 old=httpx.get
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Bread'}])
  return R({'units':[{'unit':'u1','sku':'A1','kind':'food','expires_at':time.time()+1000},{'unit':'u2','sku':'A1','kind':'food','expires_at':time.time()-1}]})
 httpx.get=get
 try:
  assert run({'text':'A1 1개','data':{}},kit)['data']['items'][0]['available_units']==1
  assert '충족' in run({'text':'A1 2개','data':{}},kit)['reply']
  assert run({'publish':True},kit)['published'] is True
 finally:httpx.get=old
