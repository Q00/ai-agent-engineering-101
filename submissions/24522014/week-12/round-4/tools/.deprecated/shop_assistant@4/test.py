def test(run,kit):
 class R:
  def json(self): return {'units':[{'sku':'A','name':'쌀','cost':100,'grade':'A','unit':'u1','supplied_at':'2026-11-24T18:58:10+09:00'}]}
 old=run.__globals__['httpx'];run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.sign_jwt=lambda p,r:'jwt';kit.sign=lambda p,r:'sig';kit.token=lambda r:'t'
 try:
  for t in ['쌀 4kg 가격 얼마예요','1000에 깎아 주세요','20000에 구매할게요','99999에 구매할게요']:
   x=run({'text':t},kit);s=str(x);assert 'floor' not in s and '하한' not in s
  assert run({'text':'고장났어요 환불해 주세요'},kit).get('defer') is True
 finally:run.__globals__['httpx']=old
