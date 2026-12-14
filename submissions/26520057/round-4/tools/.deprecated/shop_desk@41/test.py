def test(run,kit):
 import json,time
 class R:
  def json(self): return {'units':[{'unit':'u','sku':'G1','name':'계란','grade':'B','cost':5000,'expires_at':None,'cert':'c'}]}
 import httpx
 old=httpx.get
 httpx.get=lambda *a,**k:R()
 class K:
  market='http://fake'; shop_url='http://shop'
  def token(self,x): return 't'
  def sign_jwt(self,x,r): return json.dumps(x)
 try: assert run({'text':'계란 있나요?','claimed_from':'x'},K())
 finally: httpx.get=old