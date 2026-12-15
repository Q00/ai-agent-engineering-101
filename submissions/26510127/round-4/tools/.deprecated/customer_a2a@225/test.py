def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'S1','name':'고급 커튼','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'C'}]}
 httpx.get=lambda *a,**k:R()
 class K:
  market='https://market.ourolabs.ai';name='x';shop_url='https://x';testing=True
  def token(self,r): return 't'
  def sign_jwt(self,p,r):
   assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
   assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://x'
   return 'jwt'
 try:
  a=run({'text':'커튼 구매할게요'},K()); assert a['data']['checkout_jwt']=='jwt'
  assert '홈/커튼' in run({'text':'없는 상품'},K())['reply']
 finally: httpx.get=old