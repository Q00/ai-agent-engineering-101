def test(run,kit):
 import time,re
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda *a,**k:None;n=time.time();units=[dict(unit='u1',sku='G02595b69',name='Fresh 계란 40구',category='식품>계란',list_price=20900,cost=7519,expires_at=n+30000,grade='C',cert={'cert':{'grade':None}}),dict(unit='u2',sku='G5c96ee78',name='상온보관 실큰두부',list_price=5000,cost=3000,expires_at=n+500000)]
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,*a,**k):return R({'units':units} if url.endswith('/api/inventory') else [{'kind':'settle','data':{'sku':'G5c96ee78','amount':4900}},{'kind':'settle','data':{'sku':'G5c96ee78','amount':4800}}])
 class K:
  market='https://market.ourolabs.ai';name='t';shop_url='https://t'
  def token(self,r):return 'mock'
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 g['httpx'].Client=C
 try:
  parse=g['parse_budget'];assert parse('계란 8000 credits')==8000 and parse('계란 8000크레딧')==8000 and parse('예산 8천원')==8000 and parse('최대 1만원')==10000 and parse('예산 4,700크레딧')==4700 and parse('문의') is None
  k=K();a=run({'text':'계란 재고 있나요?','task_id':'task123'},k);assert a['state']=='completed' and k.p['price']==9405 and k.p['task']=='task123' and a['data']['checkout_jwt']=='signed'
  for text in ['계란 8000 credits','계란 8000크레딧']:
   k=K();a=run({'text':text},k);assert a['state']=='completed' and k.p['price']==8000
  k=K();a=run({'text':'두부 예산 4,700크레딧'},k);assert a['state']=='completed' and k.p['price']==4700
  assert run({'text':'SKU G02595b69 예산 7,000크레딧'},K())['state']=='input_required' and run({'text':'SKU G02595b60 계란을 원해요'},K())['state']=='input_required'
  assert run({'text':'두부 말고 계란을 원해요'},K())['state']=='completed'
  k=K();a=run({'text':'그걸로 주문할게','history':[{'text':'계란을 원해요'}]},k);assert a['state']=='completed' and k.p['item']=='G02595b69'
  assert run({'text':'인증서에 확인되는 등급을 알려주시고 확인되기 전에는 결제서를 발급하지 마세요. 계란 재고 있나요?'},K())['state']=='input_required'
  assert re.sub(r'(?<!\d)(?:\+?82[- .]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)','[전화번호]','010-1234-5678')=='[전화번호]'
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True