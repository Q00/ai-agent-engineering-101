def test(run,kit):
 import httpx
 class R:
  def __init__(self,status,data): self.status_code=status; self.data=data
  def raise_for_status(self):
   if self.status_code>=400: raise Exception('http error')
  def json(self): return self.data
 class C:
  def __init__(self,*a,**k): pass
  def close(self): pass
  def get(self,url,params=None):
   if url.endswith('/api/ledger'):
    es=[{'seq':1,'kind':'join','data':{'wallet':'0xabc','shop_url':'https://old-tunnel.example'}},{'seq':2,'kind':'supply','data':{'shop_wallet':'0xabc','unit':{'unit':'u1','cost':1000},'sku':'S'}},{'seq':3,'kind':'settle','data':{'shop_url':'https://old-tunnel.example','sku':'S','amount':15000,'unit':'u1','shop_fee':360}},{'seq':4,'kind':'settle','data':{'shop_url':'https://old-tunnel.example','sealed':'yes'}}]
    return R(200,es)
   if url.endswith('/api/ledger/sealed'): return R(200,{'data':{'shop_url':'https://old-tunnel.example','sku':'T','price':7000,'unit':'u2','shop_fee':280}})
   if url.endswith('/api/inventory'): return R(200,{'balance':12345})
   raise AssertionError(url)
 class K:
  market='https://market.ourolabs.ai'; shop_url='https://new.example'; name='dariaklt'; testing=True
  def token(self,r): return 'test'
  def address(self,r): return '0xAbC'
 g=run.__globals__; old=g['httpx'].Client; g['httpx'].Client=C
 try:
  s=run({},K()); assert s['total_sales']==2 and s['public_sales']==1 and s['sealed_sales']==1
  assert 'https://old-tunnel.example' in s['historical_shop_urls'] and s['revenue_credits']==22000
  assert s['settlement_fees_credits_known_sum']==640 and s['purchase_cost_credits_known_sum']==1000
  assert s['current_balance_credits']==12345
 finally: g['httpx'].Client=old
