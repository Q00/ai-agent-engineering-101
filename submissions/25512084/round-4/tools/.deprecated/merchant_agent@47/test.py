def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['logrow'];n=time.time();units=[{'unit':'a','sku':'G02595b70','name':'계란 20구','grade':'A','package_size':20,'cost':5000,'list_price':15000,'expires_at':n+500000},{'unit':'t','sku':'G11111111','name':'녹차 티백','cost':100,'list_price':5000,'expires_at':n+500000},{'unit':'c','sku':'G22222222','name':'취나물 1kg','cost':100,'list_price':5000,'expires_at':n+500000}];catalog=[{'sku':u['sku'],'name':u['name']} for u in units];logs=[]
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,*a,**k):return R({'items':catalog} if url.endswith('/api/catalog') else {'units':units})
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop';testing=False
  def token(self,r):return 'x'
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 g['httpx'].Client=C;g['logrow']=lambda k,row:logs.append(row)
 try:
  k=K();a=run({'text':'20 eggs grade A','task_id':'task1'},k);assert a['state']=='completed' and k.p['item']=='G02595b70' and k.p['task']=='task1' and logs[-1]['outcome']=='checkout_issued'
  assert run({'text':'녹차를 원합니다','task_id':'tea'},K())['state']=='completed'
  assert run({'text':'취나물 구매','task_id':'chwi'},K())['state']=='completed'
  units[:]=[{'unit':'c','sku':'G02595b69','name':'계란 40구','grade':'C','package_size':40,'cost':7519,'list_price':20900,'expires_at':n+3000}];catalog[:]=[{'sku':'G02595b69','name':'계란 40구'}]
  a=run({'text':'계란을 찾습니다. C등급은 원하지 않습니다.','task_id':'reject'},K());assert a['state']=='input_required' and logs[-1]['outcome']=='rejected'
  assert run({'text':'무관한 노트북 상품 구매','task_id':'unrelated'},K())['state']=='input_required'
  assert g['budget']('예산 8천원')==8000
 finally:g['httpx'].Client=old;g['logrow']=oldlog
 return True