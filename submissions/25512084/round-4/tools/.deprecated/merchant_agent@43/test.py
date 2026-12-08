def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda *a,**k:None;n=time.time();units=[dict(unit='uC',sku='G02595b69',name='계란 40구',list_price=20900,cost=7519,expires_at=n+300000,grade='C',package_size=40),dict(unit='uA',sku='G02595b70',name='계란 20구',list_price=15000,cost=5000,expires_at=n+500000,grade='A',package_size=20)]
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
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 g['httpx'].Client=C
 try:
  assert g['budget']('계란 8000 credits')==8000 and g['budget']('예산 8천원')==8000
  k=K();a=run({'text':'20 eggs grade A','task_id':'task123'},k);assert a['state']=='completed' and k.p['item']=='G02595b70' and k.p['task']=='task123'
  units[:]=units[:1];assert run({'text':'eggs grade A'},K())['state']=='input_required'
  assert run({'text':'20 eggs grade A'},K())['state']=='input_required'
  units[:]=[dict(unit='uA',sku='G02595b70',name='계란 20구',list_price=15000,cost=5000,expires_at=n+500000,grade='A',package_size=20)]
  k=K();a=run({'text':'그걸로 주문할게','history':[{'them':'20 eggs grade A'}]},k);assert a['state']=='completed' and k.p['item']=='G02595b70'
  assert run({'text':'SKU G02595b60 계란'},K())['state']=='input_required'
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True