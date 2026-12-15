import sys,types

def test(run,kit):
 calls=[]
 class R:
  def __init__(self,obj): self.obj=obj
  def raise_for_status(self): pass
  def json(self): return self.obj
 class C:
  def __init__(self,**kw): calls.append(kw)
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def get(self,path):
   calls.append(path)
   return R({'observed_at':123} if path=='/api/chain' else {'units':[],'observed_at':456})
 h=types.ModuleType('httpx'); h.Client=C
 b=types.ModuleType('shop'); n=types.ModuleType('shop.negotiation_bridge')
 def bridge(packet,sign):
  assert packet['args']['text']=='재고 문의'
  assert packet['inventory']['units']==[] and packet['chain']['observed_at']==123
  assert packet['observed_at']==456 and isinstance(packet['now'],int)
  assert packet['shop']=='가게' and packet['shop_url']=='https://shop.example'
  assert sign({'x':1})=='jwt'
  return {'reply':'확인','state':'completed'}
 n.local_stock_a2a=bridge; b.negotiation_bridge=n
 old={k:sys.modules.get(k) for k in ('httpx','shop','shop.negotiation_bridge')}
 sys.modules.update({'httpx':h,'shop':b,'shop.negotiation_bridge':n})
 class K:
  market='https://market.ourolabs.ai'; name='가게'; shop_url='https://shop.example'
  def token(self,r): assert r=='shop'; return 'token'
  def sign_jwt(self,p,role): assert p=={'x':1} and role=='shop'; return 'jwt'
 try:
  assert run({'text':'재고 문의','task_id':'t'},K())=={'reply':'확인','state':'completed'}
  assert calls[1:]==['/api/chain','/api/inventory']
 finally:
  for k,v in old.items():
   if v is None: sys.modules.pop(k,None)
   else: sys.modules[k]=v
