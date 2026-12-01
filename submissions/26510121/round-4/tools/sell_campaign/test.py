import sys,types
def test(run,kit):
 calls=[]
 class R:
  def __init__(self,p): self.p=p
  def raise_for_status(self): pass
  def json(self): return {'path':self.p}
 class C:
  def __init__(self,**kw): pass
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def get(self,p,**kw): calls.append((p,kw)); return R(p)
 h=types.ModuleType('httpx'); h.Client=C
 b=types.ModuleType('shop'); b.__path__=[]
 n=types.ModuleType('shop.negotiation_bridge'); q=types.ModuleType('shop.competition')
 def update(fetch,cache,own_shop,now):
  assert cache=={} and own_shop=='testshop'; fetch('/api/ledger'); cache.update(sales=[1],supply=[2])
 def campaign(p):
  assert p['ledger']==[1] and p['supply_ledger']==[2] and p['activate'] is False
  assert p['inventory']['path']=='/api/inventory' and p['shop']=='testshop'
  return {'ok':True}
 q.update_trade_evidence=update; n.local_competitive_campaign=campaign; n.local_conversion_campaign=lambda p:p
 old={k:sys.modules.get(k) for k in ('httpx','shop','shop.negotiation_bridge','shop.competition')}; sys.modules.update({'httpx':h,'shop':b,'shop.negotiation_bridge':n,'shop.competition':q})
 class K:
  market='https://market.ourolabs.ai'; shop_url='https://shop.example'; name='testshop'; testing=True
  def token(self,r): return 'token'
 try:
  assert run({'mode':'competitive','sku':'x'},K())=={'ok':True}
  assert [x[0] for x in calls]==['/api/ledger','/api/shops','/api/forum?limit=100','/api/chain','/api/inventory']
  assert run({'mode':'conversion','sku':'x'},K())['sku']=='x'
  try: run({'sku':'x'},K()); assert False
  except ValueError: pass
 finally:
  for k,v in old.items():
   if v is None: sys.modules.pop(k,None)
   else: sys.modules[k]=v
