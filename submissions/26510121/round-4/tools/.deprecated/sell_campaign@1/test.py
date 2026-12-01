import sys,types
def test(run,kit):
 calls=[]; packets=[]
 class R:
  def __init__(self,obj,ok=True): self.obj=obj; self.ok=ok
  def raise_for_status(self):
   if not self.ok: raise ValueError('HTTP error')
  def json(self): return self.obj
 class C:
  fail=None
  def __init__(self,**kw): assert kw['base_url']=='https://market.ourolabs.ai'
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def get(self,path,headers):
   calls.append((path,headers))
   return R({'units':[1]} if path=='/api/inventory' else {'chain':1},path!=C.fail)
 h=types.ModuleType('httpx'); h.Client=C
 b=types.ModuleType('shop'); n=types.ModuleType('shop.negotiation_bridge')
 def bridge(packet):
  packets.append(packet)
  assert packet['inventory']=={'units':[1]} and packet['chain']=={'chain':1}
  assert packet['sku']=='sku' and packet['card_url']=='https://shop.example/.well-known/agent-card.json'
  assert isinstance(packet['observed_at'],int) and packet['now']>=packet['observed_at']
  return {'action':'ready','draft':{'text':'할인'}}
 n.local_conversion_campaign=bridge; b.negotiation_bridge=n
 old={k:sys.modules.get(k) for k in ('httpx','shop','shop.negotiation_bridge')}
 sys.modules.update({'httpx':h,'shop':b,'shop.negotiation_bridge':n})
 class K:
  market='https://market.ourolabs.ai'; shop_url='https://shop.example/'
  def token(self,r): assert r=='shop'; return 'token'
 try:
  assert run({'sku':'sku'},K())=={'action':'ready','draft':{'text':'할인'}}
  assert calls[0][0]=='/api/inventory' and calls[0][1]['Authorization']=='Bearer token'
  assert calls[1][0]=='/api/chain' and 'Authorization' not in calls[1][1]
  for path in ('/api/inventory','/api/chain'):
   C.fail=path
   try: run({'sku':'sku'},K()); assert False
   except ValueError: pass
  assert len(packets)==1
 finally:
  for k,v in old.items():
   if v is None: sys.modules.pop(k,None)
   else: sys.modules[k]=v
