def test(run,kit):
 import httpx
 class R:
  def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':{'x':1}}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  a=run({'text':'소파 있어요?'},kit); assert '600' in a['reply'] and '전액 환불' in a['reply']
  b=run({'text':'소파 checkout'},kit); assert b['data']['checkout_jwt']
 finally: httpx.get=old