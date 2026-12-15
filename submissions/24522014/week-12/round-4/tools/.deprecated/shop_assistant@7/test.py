def test(run,kit):
 import time
 class R:
  def json(self): return {'units':[{'sku':'veg','name':'쌈채소','cost':3053,'grade':'A','unit':'u1','supplied_at':int(time.time())-3600,'expires_at':int(time.time())+86400,'list_price':9900}]}
 old=run.__globals__['httpx']; run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())}); kit.sign_jwt=lambda p,r:'jwt'; kit.sign=lambda p,r:'sig'; kit.token=lambda r:'t'
 try:
  q=run({'text':'쌈채소 얼마예요'},kit); assert q['data']['price']==6435
  q=run({'text':'쌈채소 99999에 살게요'},kit); assert q['data']['receipt']['price']==6435
  q=run({'text':'쌈채소 5000에 살게요'},kit); assert q['data']['receipt']['price']==5000
  q=run({'text':'쌈채소 깎아 주세요'},kit); assert 'checkout_jwt' not in q.get('data',{})
 finally: run.__globals__['httpx']=old
