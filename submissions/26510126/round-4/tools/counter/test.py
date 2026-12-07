def test(run,kit):
 from types import SimpleNamespace
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'unit':'u1','sku':'G159be1f8','name':'취나물','list_price':2400,'grade':'A','cert':{}},{'unit':'u2','sku':'G12345678','name':'[도드람한돈] 생 삼겹살 500g','origin':'국내산','list_price':5000,'grade':'B','cert':{}},{'unit':'u3','sku':'G87654321','name':'크래커 소비기한2027.03.22','list_price':3000,'grade':'A','cert':{}}]}
 import httpx
 kit=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://x',token=lambda x:'t',sign_jwt=lambda p,r:'jwt')
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  assert run({'text':'국내산 찌개용 돼지고기','task_id':'x'},kit)['reply'].find('삼겹살')>=0
  assert run({'text':'소비기한이 언제인가요?','task_id':'x'},kit)['reply'].find('크래커')<0
 finally: httpx.get=old