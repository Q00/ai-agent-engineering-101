def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'c','name':'커튼','kind':'goods','cost':97200,'grade':'A','unit':'c','expires_at':None,'list_price':136900},{'sku':'s','name':'플라나 소파','kind':'goods','cost':2000000,'grade':'A','unit':'s','expires_at':None,'list_price':2246800},{'sku':'w','name':'생수','kind':'food','cost':1000,'grade':'A','unit':'w','expires_at':time.time()+86400,'list_price':3000},{'sku':'r','name':'햅쌀 5kg','kind':'food','cost':9000,'grade':'A','unit':'r','expires_at':time.time()+86400,'list_price':14000},{'sku':'r2','name':'햅쌀 5kg','kind':'food','cost':9000,'grade':'A','unit':'r2','expires_at':time.time()+86400,'list_price':14000},{'sku':'v','name':'쌈채소','kind':'food','cost':3053,'grade':'A','unit':'v','expires_at':time.time()+86400,'list_price':9900}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s';run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 try:
  assert 'checkout_jwt' in run({'text':'생수 2L 6병 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'쌈채소 100에 살게요'},kit).get('data',{})
  assert 'checkout_jwt' in run({'text':'쌈채소 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'커튼 1000에 살게요'},kit).get('data',{})
  assert 'checkout_jwt' not in run({'text':'햅쌀 1000에 살게요'},kit).get('data',{})
  r=run({'text':'햅쌀 14000에 살게요'},kit);assert r.get('data',{}).get('checkout_jwt')=='j'
  r=run({'text':'쌀이 있을까요?'},kit);assert '햅쌀' in r.get('reply','') and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'안녕하세요'},kit);assert '생수' in r.get('reply','') and '없습니다' not in r.get('reply','')
  r=run({'text':'계란 있나요'},kit);assert '없습니다' in r.get('reply','') and '생수' in r.get('reply','')
  r=run({'text':'커튼 얼마예요'},kit);assert '84878' in r.get('reply','') and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'커튼 76000에 살게요'},kit);assert r.get('data',{}).get('checkout_jwt')=='j'
  r=run({'text':'커튼 75000에 살게요'},kit);assert 'checkout_jwt' not in r.get('data',{})
  assert 'checkout_jwt' not in run({'text':'소파 1000000에 살게요'},kit).get('data',{})
  r=run({'text':'생수 구매 가능한가요?'},kit);assert 'checkout_jwt' not in r.get('data',{})
 finally:run.__globals__['httpx']=old;run.__globals__.pop('open',None)
