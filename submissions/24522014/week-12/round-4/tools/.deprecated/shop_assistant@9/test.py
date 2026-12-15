def test(run,kit):
 import time
 class R:
  def json(self): return {'units':[{'sku':'r','name':'2026 햅쌀 5kg','cost':5000,'grade':'A','unit':'u','expires_at':time.time()+86400,'list_price':10000}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s'
 try:
  assert '햅쌀' in run({'text':'쌀이 있을까요?'},kit)['reply']; assert 'checkout_jwt' in run({'text':'쌀 살게요'},kit)['data']; assert 'checkout_jwt' not in run({'text':'쌀 1에 살게요'},kit).get('data',{})
 finally:run.__globals__['httpx']=old
