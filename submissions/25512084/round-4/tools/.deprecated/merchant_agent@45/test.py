def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;n=time.time();units=[{'unit':'c','sku':'G02595b69','name':'계란 40구','grade':'C','package_size':40,'cost':7519,'list_price':20900,'expires_at':n+3000},{'unit':'a','sku':'G02595b70','name':'계란 20구','grade':'A','package_size':20,'cost':5000,'list_price':15000,'expires_at':n+500000}]
 class R:
  def raise_for_status(self):pass
  def json(self):return {'units':units}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
  def token(self,r):return 'x'
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 g['httpx'].Client=C
 try:
  assert g['budget']('예산 8천원')==8000
  k=K();a=run({'text':'20 eggs grade A','task_id':'t'},k);assert a['state']=='completed' and k.p['item']=='G02595b70' and k.p['task']=='t'
  units[:]=units[:1];assert run({'text':'eggs grade A'},K())['state']=='input_required'
  assert run({'text':'20 eggs grade A'},K())['state']=='input_required'
  units[:]=[{'unit':'a','sku':'G02595b70','name':'계란 20구','grade':'A','package_size':20,'cost':5000,'list_price':15000,'expires_at':n+500000}]
  assert run({'text':'진행할게','history':[{'them':'20 eggs grade A'}]},K())['state']=='completed'
  units[:]=[{'unit':'c','sku':'G02595b69','name':'계란 40구','grade':'C','package_size':40,'cost':7519,'list_price':20900,'expires_at':n+3000}]
  k=K();a=run({'text':'계란 40구 살게','task_id':'clear'},k);assert a['state']=='completed' and k.p['price']<7519 and k.p['price']-k.p['price']//100-210>0 and '임박' in a['reply']
  units[:]=[{'unit':'c','sku':'G02595b69','name':'계란 40구','grade':'C','package_size':40,'cost':7519,'list_price':20900,'expires_at':n+3000},{'unit':'a','sku':'G02595b70','name':'계란 20구','grade':'A','package_size':20,'cost':5000,'list_price':15000,'expires_at':n+500000}]
  a=run({'text':'계란을 찾습니다. C등급은 원하지 않습니다.','task_id':'reject-c'},K());assert a['state']=='completed' and K is not None
  k=K();a=run({'text':'계란을 찾습니다. C등급은 원하지 않습니다.','task_id':'reject-c'},k);assert a['state']=='completed' and k.p['item']=='G02595b70'
  units[:]=units[:1];a=run({'text':'계란을 찾습니다. C등급은 원하지 않습니다.'},K());assert a['state']=='input_required'
 finally:g['httpx'].Client=old
 return True