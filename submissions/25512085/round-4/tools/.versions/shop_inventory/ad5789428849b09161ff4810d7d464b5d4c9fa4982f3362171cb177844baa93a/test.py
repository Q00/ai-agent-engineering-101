def test(run,kit):
 import sys,types,time
 class Resp:
  def raise_for_status(self):pass
  def json(self):return {'items':[{'sku':'V1','unit_id':'u1','name':'종합 비타민','size':'60정','grade':'A','expires_at':time.time()+86400,'cost':800,'list_price':1500,'kind':'goods'},{'sku':'T1','unit_id':'u2','name':'녹차 티백','size':'20개입','grade':'C','expires_at':time.time()+7200,'cost':600,'list_price':1200,'kind':'food'}]}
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
  all_rows=run({},K());vitamin=run({'query':'영양제'},K());miss=run({'items':[{'query':'없는상품'}]},K())
  assert all_rows['count']==2 and all(isinstance(x['selling_price'],int) and x['selling_price']>0 and x['price']==x['selling_price'] for x in all_rows['items'])
  assert vitamin['items'][0]['available_quantity']==1 and '전체 보유 재고' in miss['summary']
  return {'epoch_expiry':True,'integer_prices':True,'synonym_match':True,'unmatched_summary':True}
 finally:
  if old is None:del sys.modules['httpx']
  else:sys.modules['httpx']=old
