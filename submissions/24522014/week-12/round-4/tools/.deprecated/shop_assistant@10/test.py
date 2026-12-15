def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'c','name':'커튼','cost':5000,'grade':'A','unit':'c','expires_at':time.time()+86400,'list_price':10000},{'sku':'w','name':'생수','cost':1000,'grade':'A','unit':'w','expires_at':time.time()+86400,'list_price':3000},{'sku':'v','name':'쌈채소','cost':1000,'grade':'A','unit':'v','expires_at':time.time()+86400,'list_price':3000}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s';run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 try:assert 'checkout_jwt' in run({'text':'생수 2L 6병 살게요'},kit).get('data',{});assert 'checkout_jwt' not in run({'text':'쌈채소 100에 살게요'},kit).get('data',{})
 finally:run.__globals__['httpx']=old
