import tempfile,os,base64,json,concurrent.futures

def test(run,kit):
 g=run.__globals__;orig=g['importlib'].util.spec_from_file_location;client=g['httpx'].Client
 class L:
  def create_module(self,spec):return None
  def exec_module(self,m):
   def f(a,k):
    p={'unit':a['unit'],'task':a['task_id'],'price':a.get('price',2000),'item':'G12345678'};v=base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=');return {'reply':'ok','state':'completed','data':{'checkout_jwt':'x.'+v+'.x'}}
   m.run=f
 def spec(*a,**k):
  from importlib.machinery import ModuleSpec
  return ModuleSpec('mock',L())
 class C:
  row={'unit':'u','sku':'G12345678','expires_at':None,'cost':1000}
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**kw):return self
  def raise_for_status(self):pass
  def json(self):return {'items':[self.row]}
 old=os.getcwd()
 try:
  g['importlib'].util.spec_from_file_location=spec;g['httpx'].Client=C
  with tempfile.TemporaryDirectory(dir=os.path.join(old,'data')) as d:
   os.chdir(d)
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:r=list(ex.map(lambda t:run({'unit':'u','task_id':t},kit),['a','b']))
   assert sum('data' in x for x in r)==1
   t='a' if 'data' in r[0] else 'b';assert run({'unit':'u','task_id':t},kit)['data']==next(x['data'] for x in r if 'data' in x)
   C.row={'unit':'z','sku':'G12345678','expires_at':None,'cost':2000};assert 'data' not in run({'unit':'z','task_id':'c'},kit)
   C.row={'unit':'z','sku':'G12345678','cost':1};assert 'data' not in run({'unit':'z','task_id':'c'},kit)
 finally:
  os.chdir(old);g['importlib'].util.spec_from_file_location=orig;g['httpx'].Client=client
