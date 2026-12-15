"""Two OS-process generated-checkout race fixture. No network or live keys."""
import os,json,pathlib,tempfile,types,time,multiprocessing as mp,datetime,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[2]
def worker(source,folder,task,ready,go):
 os.chdir(folder);ns={};exec(compile(source,'actual-checkout.py','exec'),ns)
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def json(self):return self.x
 def get(url,**kwargs):
  if url.endswith('/api/inventory'):return R({'units':[{'unit': 'u-668328692249', 'sku': 'G0026722f', 'name': '무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이', 'category': '주방용품>주방용품>주방수납정리/음식보관용품', 'list_price': 4500, 'kind': 'goods', 'cost': 3190, 'supplied_at': 1795535052, 'expires_at': None, 'grade': 'A', 'cert': {'cert': {'unit': 'u-668328692249', 'sku': 'G0026722f', 'shop': 'kimchyoungman', 'kind': 'goods', 'supplied_at': 1795535046, 'expires_at': None, 'grade': 'A'}, 'sig': 'noiVWnCgCkut2h4TqdAc+T8o8kZTz+1EGCgeGoFWEH9IrXKuDLp9mQIr2sbi5iRuvvQbRGIikHvgVWUI9wxNnhw='}}]})
  if url.endswith('/api/catalog'):return R([{'sku':'G0026722f','list_price':4500}])
  raise AssertionError(url)
 def sign(payload,role):
  with open('fixture-sign-events.jsonl','a') as f:f.write(json.dumps({'task':task,'unit':payload['unit']})+'\n');f.flush();os.fsync(f.fileno())
  time.sleep(.6);return 'FIXTURE-NOT-A-REAL-JWT-'+task
 ns['httpx']=types.SimpleNamespace(get=get)
 original_load=ns['load']
 def slow_load(*args,**kwargs):
  state=original_load(*args,**kwargs);time.sleep(.4);return state
 ns['load']=slow_load
 kit=types.SimpleNamespace(name='kimchyoungman',market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda r:'fixture',sign_jwt=sign)
 ready.put(task);go.wait(10)
 if task=='TASK1':time.sleep(.15)
 try:r=ns['run']({'task_id':task,'data':{'sku':'G0026722f'},'text':''},kit)
 except Exception as e:r={'error':type(e).__name__+':'+str(e)}
 pathlib.Path(task+'.json').write_text(json.dumps(r),encoding='utf8')
if __name__=='__main__':
 source=(ROOT/'tools/shop_checkout_status/logic.py').read_text(encoding='utf8');out=ROOT/'evaluation/sales-readiness'/('final-concurrency-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'));out.mkdir();(out/'checkout-source.py').write_text(source,encoding='utf8')
 ctx=mp.get_context('spawn');ready=ctx.Queue();go=ctx.Event()
 with tempfile.TemporaryDirectory(dir=out) as td:
  children=[ctx.Process(target=worker,args=(source,td,'TASK'+str(i),ready,go)) for i in range(2)]
  for p in children:p.start()
  for _ in children:ready.get(timeout=20)
  go.set()
  for p in children:p.join(20)
  rows=[json.loads(p.read_text()) for p in pathlib.Path(td).glob('TASK*.json')];sp=pathlib.Path(td)/'fixture-sign-events.jsonl';signs=[json.loads(x) for x in sp.read_text().splitlines()] if sp.exists() else []
  result={'fixture_only':True,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'rows':rows,'signs':signs,'exitcodes':[p.exitcode for p in children],'passed':len(signs)==1 and len(rows)==2 and all(p.exitcode==0 for p in children)}
 (out/'concurrency.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(dict(out=str(out),**result),indent=2))
