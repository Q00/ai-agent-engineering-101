def test(run,kit):
 import httpx
 old=httpx.get
 def fake(url,timeout):
  assert url.endswith('/api/chain')
  return httpx.Response(200,json={'network_fee_credits':210},request=httpx.Request('GET',url))
 try:
  httpx.get=fake
  assert run({},kit)['network_fee_credits']==210
 finally:
  httpx.get=old
