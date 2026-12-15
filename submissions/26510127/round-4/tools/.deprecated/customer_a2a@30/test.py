def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self):pass
  def json(self):return {'inventory':[{'sku':'S1','name':'하늘색 커튼','category':'홈/커튼','grade':'A','unit':'U1','list_price':1000,'cert':'C'}]}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'커튼 살게요'},kit);assert x.get('data',{}).get('checkout_jwt')
  y=run({'text':'없는 소파 있나요?'},kit);assert '현재 보유 카테고리' in y['reply']
 finally:httpx.get=old