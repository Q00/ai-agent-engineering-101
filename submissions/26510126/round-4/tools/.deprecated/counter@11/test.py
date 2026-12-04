def test(run,kit):
 from types import SimpleNamespace
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'unit':'u1','sku':'G006cebbb','name':'테스트 토퍼','list_price':100,'grade':'A','cert':{}}]}
 import httpx
 kit=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://x',token=lambda x:'t',sign_jwt=lambda p,r:'jwt')
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'G006cebbb 구매할게','task_id':'same-task'},kit); assert x['data']['checkout_jwt']=='jwt'
 finally: httpx.get=old