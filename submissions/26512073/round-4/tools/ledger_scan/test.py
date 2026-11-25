def test(run,kit):
 import httpx
 old=httpx.get
 def fake(url,params,timeout):
  assert params=={'after':-100}
  return httpx.Response(200,json=[{'seq':1,'ts':1,'kind':'order','data':{'sku':'Test'}}],request=httpx.Request('GET',url))
 try:
  httpx.get=fake
  assert len(run({'match':'test'},kit)['matches'])==1
  assert not run({'kind':'sale'},kit)['matches']
 finally:
  httpx.get=old
