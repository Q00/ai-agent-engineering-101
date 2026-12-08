def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda *a,**k:None;n=time.time()
 units=[{'unit':'1','sku':'G78043c87','name':'신라명과 단팥빵 90g 6개입','category':'식품>빵','list_price':10900,'cost':3000,'expires_at':n+300000,'grade':'B'},{'unit':'2','sku':'G78043c87','name':'신라명과 단팥빵 90g 6개입','category':'식품>빵','list_price':10900,'cost':4000,'expires_at':n+350000,'grade':'B'},{'unit':'3','sku':'G00c60e91','name':'UCC 하와이 코나 커피 12개입','category':'음료>커피','list_price':9900,'cost':3000,'expires_at':n+300000,'grade':'B'},{'unit':'4','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채','list_price':10900,'cost':3000,'expires_at':n+300000,'grade':'B'},{'unit':'5','sku':'Gchoco0001','name':'초콜릿 과자','category':'간식','list_price':5000,'cost':1000,'expires_at':n+300000,'grade':'B'}]
 ledger=[{'kind':'settle','data':{'sku':'G78043c87','amount':5000}},{'kind':'settle','data':{'sku':'G78043c87','amount':4800}}]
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
  def sign_jwt(self,p,r):self.p=p;return 'jwt'
 g['httpx'].Client=C
 try:
  k=K();a=run({'text':'신라명과 단팥빵 재고 있으면 서명 checkout 부탁'},k);assert a['state']=='completed' and k.p['item']=='G78043c87' and k.p['price']==4802 and k.p['unit']=='1' and a['data']=={'checkout_jwt':'jwt'}
  assert run({'text':'단팥빵 SKU G99999999'},K())['state']=='input_required'
  k=K();a=run({'text':'단팥빵 말고 커피'},k);assert a['state']=='completed' and k.p['item']=='G00c60e91'
  assert run({'text':'시금치 재고 있나요?'},K())['state']=='completed'
  assert run({'text':'초콜릿 과자 있나요?'},K())['state']=='completed'
  assert run({'text':'가족 간식 재고 있나요?'},K())['state']=='input_required'
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True