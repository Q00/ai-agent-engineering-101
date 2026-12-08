import importlib.util,base64,json,time

def test(run,kit):
 g=run.__globals__;orig=g['importlib'].util.spec_from_file_location;old=g['httpx'].Client
 class M:
  def run(self,args,kit):return {'reply':'ok','state':'completed','data':{'checkout_jwt':args['jwt']}}
 class L:
  def create_module(self,spec):return None
  def exec_module(self,m):m.run=M().run
 def spec(*a,**k):
  from importlib.machinery import ModuleSpec
  return ModuleSpec('mock',L())
 class R:
  def raise_for_status(self):pass
  def json(self):return {'items':[{'unit':'u','sku':'G12345678','cost':1000,'expires_at':time.time()+90000}]}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 class K:
  market='https://market.ourolabs.ai'
  def token(self,r):return 'test'
 def jwt(p):return 'x.'+base64.urlsafe_b64encode(json.dumps({'unit':'u','item':'G12345678','price':p}).encode()).decode().rstrip('=')+'.x'
 try:
  g['importlib'].util.spec_from_file_location=spec;g['httpx'].Client=C
  assert 'data' not in run({'jwt':jwt(1000)},K())
  assert 'data' in run({'jwt':jwt(1300)},K())
 finally:g['importlib'].util.spec_from_file_location=orig;g['httpx'].Client=old
 return True