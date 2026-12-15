def test(run,kit):
 import httpx
 class R:
  def __init__(self,b): self.b=b
  def raise_for_status(self): pass
  def json(self): return self.b
 class C:
  body={}
  def __init__(self,*a,**k): pass
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def get(self,*a,**k): return R(self.body)
 class K:
  market='https://market.ourolabs.ai'; name='dariaklt'; shop_url='https://shop.test'
  def token(self,r): return 'mock-token'
  def sign_jwt(self,p,r): self.payload=p; return 'mock.jwt'
 g=run.__globals__; old=g['httpx'].Client; g['httpx'].Client=C
 try:
  k=K(); C.body={'units':[{'unit':'u1','sku':'S1','name':'국산 두부 500g','category':'식품>두부','list_price':5000,'cost':1000,'expires_at':2000000000,'grade':'A'},{'unit':'u2','sku':'S1','name':'국산 두부 500g','category':'식품>두부','list_price':5000,'cost':1300,'expires_at':2000000001,'grade':'B'},{'unit':'u3','sku':'S2','name':'계란 10구','category':'식품>계란','list_price':6000,'cost':1000,'expires_at':2000000000,'grade':'A'}]}
  a=run({'text':'두부','task_id':'same'},k); assert a['data']['sku']=='S1' and k.payload['unit']=='u1'; assert 'private' not in k.payload and k.payload['id']!='same'
  b=run({'text':'두부 말고 계란'},k); assert b['data']['sku']=='S2'
  c=run({'text':'계란 예산 이하 1000크레딧'},k); assert 'checkout_jwt' not in c.get('data',{})
  d=run({'text':'없는 상품'},k); assert d['state']=='input_required' and 'checkout_jwt' not in d.get('data',{})
  e=run({'text':'이거 주세요','history':[{'them':'국산 두부 500g이 있나요?'},{'you':'확인할게요.'},{'data':{'text':'두부'}}]},k); assert e['data']['sku']=='S1'
  f=run({'text':'계란 사지 말고 두부'},k); assert f['data']['sku']=='S1'
 finally: g['httpx'].Client=old
