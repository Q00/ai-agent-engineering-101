def test(run,kit):
 x=run({'op':'inventory'},kit); assert x['status']==200
 y=run({'op':'search','terms':['계란'],'limit':3},kit); assert y['status']==200 and isinstance(y['body'],list)
 z=run({'op':'inventory_search','terms':['비타민']},kit); assert z['status']==200 and isinstance(z['body'],list)
 import httpx
 oldget,oldpost=httpx.get,httpx.post
 class R:
  def __init__(self,status,body): self.status_code=status; self.body=body
  def json(self): return self.body
 try:
  httpx.get=lambda *a,**k:R(200,{'balance':3000000,'units':[]})
  httpx.post=lambda *a,**k:R(402,{'total':101,'units':[{'cost':101,'grade':'A'}]})
  assert run({'op':'buy','sku':'test','qty':1,'max_cost':100},kit)['error']=='too_expensive'
  httpx.post=lambda *a,**k:R(402,{'total':101,'units':[{'cost':50,'grade':'A'}]})
  assert run({'op':'buy','sku':'test','qty':1,'max_cost':100},kit)['error']=='total_too_expensive'
  httpx.get=lambda *a,**k:R(200,{'balance':3000000,'units':[{}]*80})
  assert run({'op':'inventory_count'},kit)['count']==80
  assert run({'op':'buy','sku':'test','qty':1,'max_cost':100},kit)['error']=='inventory_limit'
 finally:
  httpx.get,httpx.post=oldget,oldpost