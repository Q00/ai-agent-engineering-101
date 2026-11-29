def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return {'records':[{'sku':'x','grade':'A','price':100},{'sku':'x','grade':'B','price':200},{'sku':'x','grade':'A','price':300}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({},kit); assert x['prices']['x']['A']['price']==200 and x['prices']['x']['B']['price']==200 and x['file']=='test_prices.json'
 finally: httpx.get=old
