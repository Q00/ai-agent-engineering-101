def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'S1','product_name':'초록 커튼','category':'생활/커튼','list_price':1000,'units':[{'unit_id':'u1','grade':'A','cert':'c1'}]}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 class K:
  market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'
  def token(self,r): return 't'
  def sign_jwt(self,p,r): assert p['item']=='S1' and p['unit']=='u1' and p['price']==600 and p['shop_url']=='https://x'; return 'j'
 try:
  o=run({'text':'커튼 결제할게'},K()); assert o['data']['checkout_jwt']=='j'
 finally: httpx.get=old