def test(run,kit):
 import httpx,time,json
 class R:
  headers={}
  def __init__(self,url):self.url=url
  def raise_for_status(self):pass
  def json(self):
   if 'inventory' in self.url:return {'units':[{'unit':'u','sku':'G08f8a849','name':'쌀 5kg','grade':'B','cost':1000,'list_price':20000,'expires_at':time.time()+100000},{'unit':'v','sku':'G08f8a849','name':'쌀 5kg','grade':'B','cost':1200,'list_price':20000,'expires_at':time.time()+110000},{'unit':'z','sku':'G22222222','name':'만료','grade':'C','cost':1,'list_price':1000,'expires_at':time.time()-1}]}
   return {'entries':[{'kind':'settle','data':{'sku':'G08f8a849','amount':11000,'grade':'B'}},{'kind':'settle','data':{'sku':'G22222222','amount':100,'grade':'C'}}]}
 old=httpx.get;httpx.get=lambda url,**kw:R(url)
 try:
  result=run({},kit);assert len(result['rows'])==1 and '16,500' in result['rows'][0] and '만료' not in json.load(open('card.json'))['description']
 finally:httpx.get=old