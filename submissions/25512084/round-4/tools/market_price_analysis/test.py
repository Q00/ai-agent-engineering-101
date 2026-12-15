def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self):pass
  def json(self):return [{'kind':'settle','data':{'sku':'X','amount':800}},{'kind':'settle','data':{'sku':'X','amount':1000}},{'kind':'settle','data':{'sku':'Y','settlement_price':1}}]
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 old=httpx.Client;httpx.Client=C
 try:
  z=run({'items':[{'sku':'X','list_price':1200,'cost':300},{'sku':'Y','list_price':500,'cost':200}]},kit)
  assert z['prices'][0]['median_settlement_amount']==900 and z['prices'][0]['price']==882 and z['prices'][0]['profitable']
  assert z['prices'][1]['source']=='list_price' and z['prices'][1]['price']==500
 finally:httpx.Client=old
 return True
