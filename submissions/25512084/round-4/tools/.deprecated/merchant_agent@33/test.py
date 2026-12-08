def test(run,kit):
 import time
 g=run.__globals__;oc=g['httpx'].Client;ol=g['log'];g['log']=lambda *a,**k:None;now=time.time()
 units=[{'unit':'1','sku':'E','name':'신라명과 단팥빵 90g','category':'빵','list_price':10900,'cost':1000,'expires_at':now+300000,'grade':'B'},{'unit':'2','sku':'W','name':'생수 2L','category':'음료','list_price':3000,'cost':500,'expires_at':now+300000,'grade':'A'}]
 ledger=[{'kind':'settle','data':{'sku':'E','amount':5000}},{'kind':'settle','data':{'sku':'E','amount':4800}},{'kind':'settle','data':{'sku':'E','settlement_price':1}}]
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,*a,**k):return R({'units':units} if url.endswith('/api/inventory') else ledger)
 class K:
  market='https://market.ourolabs.ai';name='t';shop_url='https://t'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.p=p;self.role=r;return 'jwt'
 g['httpx'].Client=C
 try:
  k=K();a=run({'text':'신라명과 단팥빵'},k);assert a['state']=='completed';assert k.p['price']==a['data']['price'] if 'price' in a['data'] else k.p['price']==4802
  assert k.p['price']==4802 and k.p['price']-k.p['price']//100-210>1000 and k.p['price']<10900
  assert 'private' not in k.p and k.p['id'].startswith('checkout-') and k.role=='shop'
  assert a['data']=={'checkout_jwt':'jwt'}
  b=run({'text':'생수 최대 1000원'},K());assert b['state']=='input_required'
  assert run({'text':'SKU:Z99999999'},K())['state']=='input_required';assert run({'text':'환불'},K())['state']=='input_required'
 finally:g['httpx'].Client=oc;g['log']=ol
 return True