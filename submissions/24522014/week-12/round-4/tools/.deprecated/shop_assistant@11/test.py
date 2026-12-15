def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'c','name':'커튼','cost':5000,'grade':'A','unit':'c','expires_at':None,'list_price':10000},{'sku':'w','name':'생수','cost':1000,'grade':'A','unit':'w','expires_at':time.time()+86400,'list_price':3000},{'sku':'r','name':'햅쌀 5kg','cost':9000,'grade':'A','unit':'r','expires_at':time.time()+86400,'list_price':14000},{'sku':'r2','name':'햅쌀 5kg','cost':9000,'grade':'A','unit':'r2','expires_at':time.time()+86400,'list_price':14000},{'sku':'v','name':'쌈채소','cost':1000,'grade':'A','unit':'v','expires_at':time.time()+86400,'list_price':3000}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s';run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 try:
  assert 'checkout_jwt' in run({'text':'생수 2L 6병 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'쌈채소 100에 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'커튼 1000에 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'햅쌀 1000에 살게요'},kit).get('data',{})
  r=run({'text':'햅쌀 14000에 살게요'},kit);assert r.get('data',{}).get('checkout_jwt')=='j'
  r=run({'text':'쌀이 있을까요?'},kit);assert '햅쌀' in r.get('reply','') and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'안녕하세요'},kit);assert '생수' in r.get('reply','') and '없습니다' not in r.get('reply','')
  r=run({'text':'계란 있나요'},kit);assert '없습니다' in r.get('reply','') and '생수' in r.get('reply','')
  r=run({'text':'커튼 얼마예요'},kit);assert '커튼' in r.get('reply','') and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'생수 구매 가능한가요?'},kit);assert 'checkout_jwt' not in r.get('data',{})
 finally:run.__globals__['httpx']=old
