def test(run,kit):
 import json
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'SKU1','name':'고급 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'},{'sku':'SKU1','name':'고급 소파','category':'가구/소파','grade':'B','unit_id':'u2'}]}
 import httpx; old=httpx.get; httpx.get=lambda *a,**k:R(); kit.token=lambda r:'t'; kit.sign_jwt=lambda p,r:'x'; kit.name='chaewoonee'; kit.shop_url='https://shop/'; kit.market='https://market.ourolabs.ai'
 x=run({'text':'소파 구매할게요'},kit); assert x['state']=='completed' and 'checkout_jwt' in x['data']
 y=run({'text':'안녕하세요'},kit); assert y['state']=='completed' and '마감 정리 세일' in y['reply']; httpx.get=old