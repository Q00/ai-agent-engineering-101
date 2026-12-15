def test(run,kit):
 class R:
  def json(self): return {'units':[{'sku':'rice','name':'이천쌀 4kg','cost':15000,'grade':'A','unit':'u1','supplied_at':int(__import__('time').time())-3600,'list_price':24000}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.sign_jwt=lambda p,r:'jwt';kit.sign=lambda p,r:'sig';kit.token=lambda r:'t'
 try:
  q=run({'text':'이천쌀 4kg 가격 얼마예요'},kit);assert 24000<=q['data']['price']<25000
  q=run({'text':'이천쌀 4kg 구매할게요'},kit);assert 'checkout_jwt' in q['data']
  q=run({'text':'이천쌀 2만원에 살게요'},kit);assert q['data']['receipt']['price']==20000
 finally:run.__globals__['httpx']=old
