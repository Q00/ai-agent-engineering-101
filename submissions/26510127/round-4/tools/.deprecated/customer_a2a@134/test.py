import httpx
def test(run,kit):
 class R:
  def raise_for_status(self):pass
  def json(self):return {'inventory':[{'sku':'S1','product_name':'고급 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':{'x':1}}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  a=run({'text':'소파 있나요?'},kit); assert '소파' in a['reply'] and '600' in a['reply'] and '전액 환불' in a['reply']
  b=run({'text':'소파 checkout 결제할게요'},kit); assert 'checkout_jwt' in b['data']
 finally:httpx.get=old