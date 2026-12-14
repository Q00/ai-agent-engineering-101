def test(run,kit):
 import httpx,time,json
 class R:
  def __init__(self,url):self.url=url
  def raise_for_status(self):pass
  def json(self):return {'units':[{'unit':'u','sku':'G11111111','name':'쌀','grade':'B','cost':1000,'list_price':10000,'expires_at':time.time()+100000},{'unit':'v','sku':'G22222222','name':'만료','grade':'C','cost':1,'list_price':1000,'expires_at':time.time()-1}]} if 'inventory' in self.url else {'entries':[{'kind':'settle','data':{'item':'G11111111','amount':5000}}]}
 old=httpx.get;httpx.get=lambda url,**kw:R(url)
 try:
  result=run({},kit);assert '4,500' in result['rows'][0] and '만료' not in json.load(open('card.json'))['description']
 finally:httpx.get=old