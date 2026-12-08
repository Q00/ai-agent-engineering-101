def test(run,kit):
 import httpx
 units=[{'unit':'u1','sku':'S1','name':'국산 두부 500g','category':'식품 두부','package_size':'500g','list_price':5000,'cost':1000,'expires_at':2000000000,'grade':'A'},{'unit':'u2','sku':'S1','name':'국산 두부 500g','category':'식품 두부','package_size':'500g','list_price':5000,'cost':500,'expires_at':2000000001,'grade':'A'},{'unit':'u3','sku':'S2','name':'계란 10구','category':'식품 계란','package_size':'10구','list_price':6000,'cost':1000,'expires_at':2000000000,'grade':'A'}]
 class R:
  def raise_for_status(self):pass
  def json(self):return {'units':units}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 class K:
  market='https://market.ourolabs.ai';name='test';shop_url='https://test'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.p=p;return 'mock'
 g=run.__globals__;oc=g['httpx'].Client;ol=g['log'];g['httpx'].Client=C;g['log']=lambda *a,**k:None
 try:
  k=K();a=run({'text':'두부'},k);assert a['state']=='completed' and a['data']['sku']=='S1' and k.p['unit']=='u2' and 'private' not in k.p and k.p['id']!=k.p['task']
  assert run({'text':'계란 말고 두부'},K())['data']['sku']=='S1'
  assert run({'text':'두부 예산 이하 1000'},K())['state']=='input_required'
  assert run({'text':'500g 두부'},K())['data']['sku']=='S1'
  assert run({'text':'두부 2개 주문'},K())['data']['requested_quantity']==2
  assert run({'text':'계란'},K())['data']['sku']=='S2'
  assert run({'text':'그걸로','history':[{'them':'계란 10구','you':'계란 안내'}]},K())['data']['sku']=='S2'
  assert '주문 ID' in run({'text':'환불 요청'},K())['reply']
  assert run({'text':'없는 상품'},K())['state']=='input_required'
 finally:g['httpx'].Client=oc;g['log']=ol
 return True