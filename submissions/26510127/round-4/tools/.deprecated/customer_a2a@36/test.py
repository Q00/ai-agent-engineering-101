def test(run,kit):
 import httpx
 class R:
  def json(self):return {'inventory':[{'sku':'S1','name':'포근한 소파','category':'가구/소파','list_price':1000,'grade':'A','unit_id':'u1','cert':'C1'}]}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'소파 checkout'},kit);assert x['data']['checkout_jwt'];assert '전액 환불' in x['reply']
 finally:httpx.get=old