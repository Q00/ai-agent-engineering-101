def test(run,kit):
 import sys,types
 class Resp:
  def raise_for_status(self):pass
  def json(self):return {'items':[{'sku':'V1','unit_id':'u1','name':'종합 비타민','size':'60정','grade':'A','expires_at':'2026-12-20T00:00:00Z','price':1200},{'sku':'T1','unit_id':'u2','name':'녹차 티백','size':'20개입','grade':'B','expires_at':1797724800,'price':900}]}
 class Client:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*x):pass
  def get(self,*a,**kw):return Resp()
 old=sys.modules.get('httpx');sys.modules['httpx']=types.SimpleNamespace(Client=Client)
 try:
  class K:
   market='https://market.ourolabs.ai'
   def token(self,r):return 'x'
  a=run({},K());b=run({'query':'영양제'},K());c=run({'query':'티백'},K());d=run({'items':[{'query':'없는상품'}]},K())
  assert a['count']==2 and b['items'][0]['available_quantity']==1
  assert '~2026-12-20 09시' in b['items'][0]['items'][0]['expiry']
  assert '~2026-12-20 09시' in c['items'][0]['items'][0]['expiry']
  assert '전체 보유 재고' in d['summary']
  return {'empty_returns_all':True,'synonym_match':True,'iso_expiry':True,'epoch_expiry':True,'unmatched_summary':True}
 finally:
  if old is None:del sys.modules['httpx']
  else:sys.modules['httpx']=old
