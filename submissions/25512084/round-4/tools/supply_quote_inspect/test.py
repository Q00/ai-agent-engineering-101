def test(run,kit):
 import httpx
 old=httpx.post
 class R:
  status_code=402
  def json(self): return {'total':2000,'units':[{'grade':'B'}]}
 try:
  httpx.post=lambda *a,**k:R()
  kit.token=lambda role:'token'
  assert run({'sku':'G1'},kit)['body']['units'][0]['grade']=='B'
  assert run({},kit)['error']=='sku_required'
 finally: httpx.post=old
