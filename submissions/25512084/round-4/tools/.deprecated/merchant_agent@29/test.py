def test(run,kit):
 import httpx
 units=[{'unit':'1','sku':'A','name':'콩나물 1kg','category':'채소','package_size':'1kg','list_price':5000,'cost':1000,'expires_at':2000000000,'grade':'A'},{'unit':'2','sku':'B','name':'생수 2L','category':'음료','package_size':'2L','list_price':3000,'cost':500,'expires_at':2000000000,'grade':'A'},{'unit':'3','sku':'C','name':'두부 500g','category':'식품','package_size':'500g','list_price':5000,'cost':500,'expires_at':2000000000,'grade':'A'},{'unit':'4','sku':'D','name':'물티슈 100매','category':'생활용품','package_size':'100매','list_price':2500,'cost':500,'expires_at':2000000000,'grade':'A'}]
 class R:
  def raise_for_status(self):pass
  def json(self):return {'units':units}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 class K:
  market='https://market.ourolabs.ai';name='t';shop_url='https://t'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.p=p;return 'mock-jwt'
 g=run.__globals__;oldc=g['httpx'].Client;oldl=g['log'];g['httpx'].Client=C;g['log']=lambda *a,**k:None
 try:
  k=K();assert run({'text':'생수 있어요?'},k)['data']['sku']=='B'
  assert run({'text':'물 있어요?'},K())['data']['sku']=='B'
  assert run({'text':'콩나물 있어요?'},K())['data']['sku']=='A'
  assert run({'text':'물티슈'},K())['data']['sku']=='D'
  assert run({'text':'SKU:Z99999999'},K())['state']=='input_required'
  assert run({'text':'SKU:B'},K())['data']['sku']=='B'
  assert run({'text':'두부'},k)['state']=='completed'
  a=run({'text':'두부'},k);assert a['state']=='completed' and k.p['id'].startswith('checkout-') and 'private' not in k.p
  assert run({'text':'환불 요청'},K())['state']=='input_required'
 finally:g['httpx'].Client=oldc;g['log']=oldl
 return True