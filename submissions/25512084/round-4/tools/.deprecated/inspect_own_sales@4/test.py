def test(run,kit):
 import httpx
 class R:
  def __init__(self,status,data): self.status_code=status; self.data=data
  def raise_for_status(self):
   if self.status_code>=400: raise Exception('http error')
  def json(self): return self.data
 class C:
  def __init__(self,*a,**k): pass
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def close(self): pass
  def get(self,url,params=None):
   if url.endswith('/api/ledger'): return R(200,[{'seq':1,'kind':'supply','data':{'shop_wallet':'0xabc','shop_url':'https://old-tunnel.example','unit':{'unit':'u1','cost':1000},'sku':'S'}},{'seq':2,'kind':'settle','data':{'shop_wallet':'0xabc','shop_url':'https://old-tunnel.example','order':'o1','sku':'S','amount':15000,'unit':'u1','tx_hash':'0x1','shop_fee':360,'market_fee':300,'buyer_fee':360}},{'seq':3,'kind':'settle','data':{'shop_wallet':'0xabc','shop_url':'https://old-tunnel.example','sealed':'x','order':'o2'}}])
   if url.endswith('/api/ledger/sealed'): return R(200,{'data':{'shop_wallet':'0xabc','shop_url':'https://old-tunnel.example','order':'o2','sku':'T','price':7000,'unit':'u2','tx_hash':'0x2','shop_fee':280,'market_fee':140}})
   if url.endswith('/api/inventory'): return R(200,{'balance':12345})
   raise AssertionError(url)
 class K:
  market='https://market.ourolabs.ai'; shop_url='https://new-tunnel.example'; name='dariaklt'; testing=True
  def token(self,r): return 'test'
  def address(self,r): return '0xAbC'
 g=run.__globals__; old=g['httpx'].Client; g['httpx'].Client=C
 try:
  s=run({},K()); assert s['total_sales']==2 and s['sealed_sales']==1 and s['public_sales']==1
  assert 'https://old-tunnel.example' in s['historical_shop_urls']
  assert s['revenue_credits']==22000 and s['settlement_fees_credits_known_sum']==640
  assert s['purchase_cost_credits_known_sum']==1000 and s['realized_profit_estimate_credits'] is None
  assert s['current_balance_credits']==12345
 finally: g['httpx'].Client=old
