def test(run,kit):
 import httpx,time,json
 class R:
  headers={}
  def raise_for_status(self):pass
  def json(self):return {'units':[{'unit':'u','sku':'G11111111','name':'쌀','grade':'B','cost':1000,'list_price':10000,'expires_at':time.time()+100000}]} if self.inventory else {'entries':[{'kind':'settle','data':{'item':'G11111111','amount':5000}}]}
 old=httpx.get
 def get(url,**kwargs):
  r=R();r.inventory='inventory' in url;return r
 httpx.get=get
 try:
  result=run({},kit);assert '4,500' in result['rows'][0]
  assert '4,500' in json.load(open('card.json'))['description']
 finally:httpx.get=old
