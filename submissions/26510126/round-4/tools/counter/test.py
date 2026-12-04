def test(run,kit):
 from types import SimpleNamespace
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'unit':'u1','sku':'G159be1f8','name':'취나물','list_price':2400,'grade':'A','cert':{}}]}
 import httpx
 kit=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://x',token=lambda x:'t',sign_jwt=lambda p,r:'jwt')
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'포럼에 올리신 [반찬천국] 취나물 재고가 있나요? 구매할게','data':{'item':'취나물'},'task_id':'same-task'},kit); assert x['data']['checkout_jwt']=='jwt'
 finally: httpx.get=old