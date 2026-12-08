import tempfile,os,base64,json,concurrent.futures,uuid

def test(run,kit):
 g=run.__globals__;orig=g['importlib'].util.spec_from_file_location
 class L:
  def create_module(self,spec):return None
  def exec_module(self,m):
   def f(a,k):
    p={'unit':a['unit'],'task':a['task_id']};v=base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=');return {'reply':'ok','state':'completed','data':{'checkout_jwt':'x.'+v+'.x'}}
   m.run=f
 def spec(*a,**k):
  from importlib.machinery import ModuleSpec
  return ModuleSpec('mock',L())
 try:
  g['importlib'].util.spec_from_file_location=spec;u=str(uuid.uuid4())
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:r=list(ex.map(lambda t:run({'unit':u,'task_id':t},kit),['a','b']))
  assert sum('data' in x for x in r)==1
  t='a' if 'data' in r[0] else 'b';again=run({'unit':u,'task_id':t},kit);assert again['data']==next(x['data'] for x in r if 'data' in x)
 finally:g['importlib'].util.spec_from_file_location=orig
