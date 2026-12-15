def test(run,kit):
 kit.market='https://market.ourolabs.ai';kit.name='x';kit.shop_url='https://shop';kit.token=lambda r:'t';kit.sign_jwt=lambda p,r:'jwt'
 import httpx
 class R:
  def json(self):return {'inventory':[{'sku':'S1','name':'포근한 이불','category':'침구 > 이불','grade':'A','list_price':1000,'unit_id':'u1','cert':'c'}]}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  assert '보유 1개' in run({'text':'이불 있어?'},kit)['reply'];assert run({'text':'이불 결제할게'},kit)['data']['checkout_jwt']=='jwt'
 finally:httpx.get=old