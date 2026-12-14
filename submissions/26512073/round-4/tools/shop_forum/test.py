def test(run,kit):
 import httpx
 old=httpx.get
 def fake(url,params,timeout):
  assert url.endswith('/api/forum') and params=={'limit':100}
  return httpx.Response(200,json=[])
 try:
  httpx.get=fake
  assert run({'limit':101},kit)=={'status':200,'data':[]}
 finally:
  httpx.get=old
