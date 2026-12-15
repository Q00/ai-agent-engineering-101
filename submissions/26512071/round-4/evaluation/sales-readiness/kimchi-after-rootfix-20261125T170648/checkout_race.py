"""Isolated two-process race on exact installed source. No real kit/key/network."""
import os,json,pathlib,tempfile,types,time,multiprocessing as mp,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent

def worker(source,folder,task,ready,go):
 os.chdir(folder);ns={};exec(compile(source,'actual-checkout.py','exec'),ns)
 now=int(time.time());u={'unit':'FIXTURE-KIMCHI','sku':'G02f9f99c','grade':'B','kind':'food','expires_at':now+3600}
 u['cert']={'cert':{'unit':u['unit'],'sku':u['sku'],'shop':'kimchyoungman','kind':'food','supplied_at':now-10,'expires_at':u['expires_at'],'grade':'A'},'sig':'fixture-certificate'}
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def json(self):return self.x
 def get(url,**kwargs):
  time.sleep(.25)
  if url.endswith('/api/inventory'):return R({'units':[u]})
  if url.endswith('/api/catalog'):return R([{'sku':u['sku'],'list_price':14500}])
  raise AssertionError(url)
 def sign(payload,role):
  st=json.loads(pathlib.Path('kimchi_checkout_state_v1.json').read_text());assert st['reservations'][task]['state']=='RESERVED'
  with open('fixture-sign-events.jsonl','a') as f:f.write(json.dumps({'task':task,'unit':payload['unit']})+'\n');f.flush();os.fsync(f.fileno())
  time.sleep(.3);return 'FIXTURE-NOT-A-REAL-JWT-'+task
 ns['httpx']=types.SimpleNamespace(get=get)
 kit=types.SimpleNamespace(testing=False,name='kimchyoungman',market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda r:'fixture',sign_jwt=sign)
 ready.put(task);go.wait(10)
 r=ns['run']({'task_id':task,'data':{'sku':u['sku'],'qty':1,'price':14500,'claim':'B','grade':'B'}},kit)
 pathlib.Path(task+'.json').write_text(json.dumps(r),encoding='utf8')

if __name__=='__main__':
 path=ROOT/'tools/kimchi_customer_checkout/logic.py';source=path.read_text(encoding='utf8');ctx=mp.get_context('spawn');ready=ctx.Queue();go=ctx.Event()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  children=[ctx.Process(target=worker,args=(source,td,'TASK'+str(i),ready,go)) for i in range(2)]
  for p in children:p.start()
  for p in children:ready.get(timeout=20)
  go.set()
  for p in children:p.join(20)
  rows=[json.loads(p.read_text()) for p in pathlib.Path(td).glob('TASK*.json')];sp=pathlib.Path(td)/'fixture-sign-events.jsonl';signs=[json.loads(x) for x in sp.read_text().splitlines()] if sp.exists() else []
  result={'fixture_only':True,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'rows':rows,'signs':signs,'exitcodes':[p.exitcode for p in children]}
  result['passed']=len(signs)==1 and len(rows)==2 and sum(r.get('state')=='completed' for r in rows)==1 and all(p.exitcode==0 for p in children)
 (OUT/'checkout-race.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));assert result['passed']
