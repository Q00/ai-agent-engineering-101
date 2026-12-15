def test(run,kit):
 import httpx
 class R:
  def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 커튼','category':'홈>패브릭','grade':'A','list_price':1000,'unit_id':'U1','cert':'C'}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'커튼 구매할게요'},kit)
  assert x.get('data',{}).get('checkout_jwt')
  assert '전액 환불' in x['reply'] and '마감 정리 세일' in x['reply']
 finally: httpx.get=old