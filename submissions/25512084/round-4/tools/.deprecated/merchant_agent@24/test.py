def test(run,kit):
 import httpx
 class R:
  def __init__(self,b):self.b=b
  def raise_for_status(self):pass
  def json(self):return self.b
 class C:
  body={}
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R(self.body)
 class K:
  market='https://market.ourolabs.ai';name='testshop';shop_url='https://shop.test'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.payload=p;return 'mock.jwt'
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['httpx'].Client=C;g['log']=lambda *a:None
 C.body={'units':[{'unit':'u1','sku':'S1','name':'국산 두부 500g','category':'식품>두부','list_price':5000,'cost':1000,'expires_at':2000000000,'grade':'A'},{'unit':'u2','sku':'S1','name':'국산 두부 500g','category':'식품>두부','list_price':5000,'cost':500,'expires_at':2000000001,'grade':'A'},{'unit':'u3','sku':'S2','name':'계란 10구','category':'식품>계란','list_price':6000,'cost':1000,'expires_at':2000000000,'grade':'A'}]}
 try:
  k=K();a=run({'text':'두부'},k);assert a['state']=='completed' and a['data']['sku']=='S1' and k.payload['unit']=='u2' and 'private' not in k.payload
  assert run({'text':'계란 말고 두부'},K())['data']['sku']=='S1'
  assert 'checkout_jwt' not in run({'text':'계란 예산 이하 1000크레딧'},K()).get('data',{})
  assert run({'text':'없는 상품'},K())['state']=='input_required'
  h=[{'them':'국산 두부 있나요?'},{'you':'확인할게요.'},{'data':{'text':'두부'}}];assert run({'text':'이거 주세요','history':h},K())['data']['sku']=='S1'
  assert run({'text':'40구 계란 말고 두부'},K())['data']['sku']=='S1'
  assert '주문 ID' in run({'text':'환불하고 싶어요'},K())['reply']
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True