def test(run,kit):
 import hashlib,base64,httpx
 assert 'error' in run({},kit)
 jwt='test';h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
 old_shop_url=kit.shop_url
 if not isinstance(kit.shop_url,str) or not kit.shop_url:kit.shop_url='https://shop.test'
 b={'order':{},'checkout_jwt':jwt,'checkout_mandate':{'mandate':{'vct':'mandate.checkout.1','checkout_hash':h,'checkout_jwt':jwt,'order':'1'},'sig':'x'},'payment_mandate':{'mandate':{'vct':'mandate.payment.1','checkout_hash':h,'order':'1','payee':kit.shop_url},'sig':'x'}}
 old=httpx.Client
 class Resp:
  status_code=503
  def json(self):return {'error':'chain unavailable'}
 class Client:
  calls=0
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def post(self,*a,**kw):Client.calls+=1;return Resp()
 try:
  httpx.Client=Client
  assert run({'body':b},kit)['needs_recovery'] and Client.calls==2
  Resp.status_code=200;Resp.json=lambda self:{'settled':True}
  assert not run({'body':b},kit)['needs_recovery']
  b['payment_mandate']['mandate']['checkout_hash']='bad'
  assert 'error' in run({'body':b},kit)
 finally:
  httpx.Client=old
  kit.shop_url=old_shop_url
