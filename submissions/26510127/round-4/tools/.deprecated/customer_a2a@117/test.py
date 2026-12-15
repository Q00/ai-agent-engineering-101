def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','quantity':2,'list_price':1000,'units':[{'unit_id':'u1','grade':'A','cert':'C1'}]}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  a=run({'text':'소파 보여줘'},kit)
  assert '소파' in a['reply'] and '600' in a['reply'] and '전액 환불' in a['reply']
  b=run({'text':'소파 결제할게'},kit)
  assert isinstance(b.get('data',{}).get('checkout_jwt'),str) and b['data']['checkout_jwt']
  assert '현재 보유 카테고리' in run({'text':'없는 물건'},kit)['reply']
 finally: httpx.get=old