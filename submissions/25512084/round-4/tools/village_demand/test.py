def test(run,kit):
 import httpx
 class R:
  status_code=200
  def json(self): return {'demand':[{'sku':'S1'}]}
 old=httpx.get
 httpx.get=lambda *a,**k:R()
 try:
  x=run({},kit); assert x['status']==200 and x['body']['demand'][0]['sku']=='S1'
 finally: httpx.get=old
