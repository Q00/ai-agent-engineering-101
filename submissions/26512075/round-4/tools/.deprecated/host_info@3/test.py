import logic

def test(run,kit):
 calls=[]
 class Response:
  status_code=200
  def json(self): return {'ok':True}
 class Client:
  def __init__(self,**kw): pass
  def __enter__(self): return self
  def __exit__(self,*args): pass
  def get(self,url): calls.append(url); return Response()
 old=logic.httpx.Client
 logic.httpx.Client=Client
 try:
  r=run({},kit)
  assert len(calls)==3 and all(x.startswith(kit.shop_url.rstrip('/')+'/') for x in calls)
  assert r['/r4-checkout/1']['status']==200
 finally: logic.httpx.Client=old
