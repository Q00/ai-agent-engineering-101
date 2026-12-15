def test(run,kit):
 from types import SimpleNamespace
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'unit':'u1','sku':'G159be1f8','name':'취나물','list_price':2400,'grade':'A','cert':{}},{'unit':'u2','sku':'G12345678','name':'크리넥스 3겹 24롤','list_price':5000,'grade':'B','cert':{}},{'unit':'u3','sku':'G87654321','name':'후디스 그릭요거트 450g','list_price':3000,'grade':'A','cert':{}}]}
 import httpx
 kit=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://x',token=lambda x:'t',sign_jwt=lambda p,r:'jwt')
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  assert run({'text':'포럼 반찬천국 취나물 구매할게','task_id':'same'},kit)['state']=='completed'
  assert run({'text':'크리넥스 3겹 24롤 3개 구매할게','task_id':'same'},kit)['state']=='input_required'
  assert run({'text':'후디스 그릭요거트 450g 2개 주문할게','task_id':'same'},kit)['state']=='input_required'
 finally: httpx.get=old