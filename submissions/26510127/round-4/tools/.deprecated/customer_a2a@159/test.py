def test(run,kit):
 import logic
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','grade':'A','unit_id':'u1','cert':'c1','list_price':1000,'qty':1}]}
 old=logic.httpx.get; logic.httpx.get=lambda *a,**k:R()
 class K:
  market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
  def token(self,r): return 't'
  def sign_jwt(self,p,r):
   assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
   assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://x'; return 'jwt'
 a=run({'text':'소파 구매할게요'},K()); assert a['data']['checkout_jwt']=='jwt'
 b=run({'text':'없는 과자'},K()); assert '가구' in b['reply']
 logic.httpx.get=old
