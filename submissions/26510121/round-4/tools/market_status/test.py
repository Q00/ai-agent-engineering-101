def test(run,kit):
 g=run.__globals__; http=g['httpx']; old=http.get
 class R:
  status_code=200; is_success=True
  def __init__(self,b): self.b=b
  def json(self): return self.b
 class K:
  market='https://market.ourolabs.ai'; name='shop'; shop_url='https://shop.example/'
  def token(self,r): return 'test'
 try:
  http.get=lambda *a,**kw:R({'units':[{'sku':'a','grade':'A','expires_at':123}]})
  x=run({'paths':['api/inventory'],'compact':True},K())['results'][0]; assert x['path']=='/api/inventory' and x['body']['total']==1
 finally: http.get=old
