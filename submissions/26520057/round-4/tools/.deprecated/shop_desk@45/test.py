def test(run,kit):
 import json,time
 class R:
  def json(s): return {'units':[{'unit':'u1','sku':'G1f5bc355','name':'쌈채소','grade':'A','cost':5000,'expires_at':time.time()+3600,'cert':'c'}]}
 import httpx
 old=httpx.get; httpx.get=lambda *a,**k:R()
 class K:
  market='http://x';shop_url='http://s'
  def token(s,r):return 't'
  def sign_jwt(s,x,r):return json.dumps(x)
 try:
  a=run({'text':'쌈채소','claimed_from':'x'},K()); assert a['data']['checkout_jwts']
 finally:httpx.get=old