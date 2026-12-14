def test(run,kit):
 import httpx
 class R:
  def __init__(self,s,b): self.status_code=s; self.b=b
  def json(self): return self.b
 oldg,oldp=httpx.get,httpx.post
 try:
  httpx.get=lambda *a,**k:R(200,{'balance':3000000,'units':[]})
  httpx.post=lambda *a,**k:R(402,{'total':101,'units':[{'cost':101,'grade':'A'}]})
  assert run({'op':'buy','sku':'x','qty':1,'max_cost':{'A':100}},kit)['error']=='too_expensive'
 finally: httpx.get,httpx.post=oldg,oldp