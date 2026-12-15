def test(run,kit):
 import httpx
 class R:
  def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 커튼','category':'홈/커튼','grade':'A','list_price':1000,'unit_id':'u1','cert':'c'}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({'text':'커튼 사고 싶어요','task_id':'t1'},kit)
  assert x['state']=='completed' and 'checkout_jwt' in x['data']
  assert run({'text':'없는 물건'},kit)['state']=='completed'
 finally: httpx.get=old