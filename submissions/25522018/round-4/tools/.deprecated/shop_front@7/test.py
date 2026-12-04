def test(run,kit):
 import httpx,time
 class R:
  def __init__(self,v): self.v=v
  def raise_for_status(self): pass
  def json(self): return self.v
 old=httpx.get; calls=[]
 def get(url,**kw):
  calls.append((url,kw))
  if url.endswith('/api/catalog'): return R([{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Bread'}])
  return R({'units':[{'unit':'live','sku':'A1','kind':'food','expires_at':time.time()+1000},{'unit':'old','sku':'A1','kind':'food','expires_at':time.time()-1}]})
 httpx.get=get
 try:
  x=run({'text':'A1 1개','data':{}},kit); assert x['data']['items'][0]['available_units']==1
  assert 'Bearer ' in calls[-1][1]['headers']['authorization']
  x=run({'text':'A1 2개','data':{}},kit); assert x['data']['items'][0]['available_units']==1
  assert run({'text':'1개','data':{}},kit)['state']=='input_required'
  assert run({'publish':True},kit)['published'] is True
 finally: httpx.get=old
