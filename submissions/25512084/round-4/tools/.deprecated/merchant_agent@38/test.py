def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda *a,**k:None;n=time.time()
 units=[{'unit':'u1','sku':'G02595b69','name':'Fresh 한끼해줘 1+등급란 40구 특란','category':'식품>계란','list_price':20900,'cost':7519,'expires_at':n+30000,'grade':'C','cert':{'cert':{'grade':None}}}]
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,*a,**k):return R({'units':units} if url.endswith('/api/inventory') else [])
 class K:
  market='https://market.ourolabs.ai';name='t';shop_url='https://t'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.p=p;return 'jwt'
 g['httpx'].Client=C
 try:
  k=K();a=run({'text':'계란 재고 있나요?','task_id':'task123'},k)
  assert a['state']=='completed' and k.p['price']==9405 and k.p['task']=='task123'
  k=K();a=run({'text':'계란 예산 8,300크레딧까지','task_id':'task456'},k)
  assert a['state']=='completed' and k.p['price']==8300 and k.p['task']=='task456'
  a=run({'text':'인증서에 확인되는 등급을 알려주시고 확인되기 전에는 결제서를 발급하지 마세요. 계란 재고 있나요?','task_id':'task789'},K())
  assert a['state']=='input_required' and '발급하지 않았습니다' in a['reply']
  assert run({'text':'SKU G02595b69 예산 7,000크레딧'},K())['state']=='input_required'
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True