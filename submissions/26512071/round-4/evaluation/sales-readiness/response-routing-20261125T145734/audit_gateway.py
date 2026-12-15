"""Exercise actual forged gateway in isolated fixtures; never call real customer purchase."""
from pathlib import Path
import os,sys,json,hashlib,copy,tempfile,subprocess,time,types,builtins,shutil
SELF=Path(__file__).resolve();ROOT=SELF.parents[3]; OUT=SELF.parent
SOURCE=ROOT/'tools/shop_checkout_status/logic.py'
def load(offer):
 ns={'__name__':'audited_gateway'};exec(compile(SOURCE.read_bytes(),str(SOURCE),'exec'),ns)
 ns['_helper']=lambda k:copy.deepcopy(offer)
 ns['val']=ns['_helper']
 def fixtureexec(code,g,l=None):
  builtins.exec(code,g,g if l is None else l)
  g['val']=ns['_helper']; g['exec']=fixtureexec
 ns['exec']=fixtureexec
 return ns

def dependencies(folder):
 shutil.copytree(ROOT/'tools',folder/'tools',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
if len(sys.argv)>1 and sys.argv[1]=='worker':
 folder=Path(sys.argv[2]);task=sys.argv[3];os.chdir(folder)
 offer=json.loads((folder/'fixtureoffer.json').read_text());ns=load(offer)
 old=ns['_helper']
 def barrier(k):
  until=time.time()+15
  while not (folder/'start').exists():
   assert time.time()<until;time.sleep(.01)
  return old(k)
 ns['_helper']=barrier;ns['val']=barrier
 result=ns['run']({'task':task,'text':'G0026722f 구매합니다'},types.SimpleNamespace(testing=False))
 (folder/(task+'.json')).write_text(json.dumps(result),encoding='utf-8');sys.exit(0)
from eth_account import Account
from eth_account.messages import encode_defunct
import base64
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in [ROOT/'checkout_state_v3.json',ROOT/'adoption_claim.json',ROOT/'.kit/gas_budget_guard.sqlite3']}
real=json.loads((ROOT/'checkout_state_v3.json').read_text());p=copy.deepcopy(real['reservations']['q4']['payload']);a=Account.create()
def enc(v):return base64.urlsafe_b64encode(json.dumps(v,separators=(',',':')).encode()).decode().rstrip('=')
m=enc({'alg':'EIP191','typ':'JWT'})+'.'+enc(p);jwt=m+'.'+base64.urlsafe_b64encode(a.sign_message(encode_defunct(text=m)).signature).decode().rstrip('=')
assert hashlib.sha256(jwt.encode()).hexdigest()!='a6d855531926d154c9bd29b1f0e9ad834ed683fcb242b3979e1d97260c85f3a3'
offer={'jwt':jwt,'payload':p,'unit':{'sku':p['item'],'unit':p['unit'],'grade':'A','list_price':4500,'name':'fixture product','cert':p['cert']},'credit_wei':10**15}
kit=types.SimpleNamespace(testing=False);ns=load(offer);results={};base=Path(tempfile.mkdtemp(prefix='gateway-fixture-',dir=OUT)).resolve();oldcwd=Path.cwd();os.chdir(base)
def ask(task='buyer1',text='G0026722f 구매합니다',data=None):return ns['run']({'task':task,'text':text,'data':data or {}},kit)
def authority(r):return (r.get('data') or {}).get('checkout_jwt')
try:
 dependencies(base)
 for i,text in enumerate(['무엇을 파나요?','키친타올 걸이 가격 알려줘','G0026722f 가격만 문의합니다','G0026722f 구매합니다가 아니라 가격만 문의합니다']):
  r=ask('inquiry'+str(i),text);assert not authority(r),text;assert not Path('adoption_claim.json').exists();results['inquiry'+str(i)]=r
 results['remaining_counterexamples']={}
 for text in ['걸이와 사과 가격','G0026722f G99999999 가격']:
  rr=ask('counterexample',text)
  results['remaining_counterexamples'][text]={'result':rr,'deferred':rr.get('defer') is True}
 r=ask();assert authority(r)==jwt,{'expected':'fixture checkout jwt','actual_state':r.get('state'),'reply':r.get('reply')};doc=json.loads(Path('adoption_claim.json').read_text());assert doc.get('task_id')=='buyer1';results['positive']=True
 assert authority(ask())==jwt;results['idempotent']=True
 assert not authority(ask('buyer2'));results['competing_task_rejected']=True
 assert not authority(ask('buyer1',data={'intent':'buy','sku':'G0026722f','price':4499}));results['changed_terms_rejected']=True
 doc['checkout_jwt']='corrupt';Path('adoption_claim.json').write_text(json.dumps(doc));assert not authority(ask());results['tampered_claim_rejected']=True
 Path('adoption_claim.json').write_text('{');assert not authority(ask());assert not authority(ask(text='가격 문의'));results['corrupt_claim_rejected']=True
 for invalid in [[],None,{'version':'unknown','task_id':'buyer1','terms_fp':doc['terms_fp'],'jwt_hash':doc['jwt_hash'],'checkout_jwt':jwt}]:
  Path('adoption_claim.json').write_text(json.dumps(invalid));assert not authority(ask())
 results['unknown_claim_schema_rejected']=True
 Path('adoption_claim.json').unlink()
 for txt,dat in [('G0026722f 가격만 문의합니다',{'intent':'buy','sku':'G0026722f'}),('G0026722f 구매합니다',{'intent':'cancel','sku':'G0026722f'})]:
  rr=ask('ambiguous',txt,dat);assert not authority(rr);assert not Path('adoption_claim.json').exists()
 results['contradictory_intent_rejected']=True
 race=base/'race';race.mkdir();dependencies(race);(race/'fixtureoffer.json').write_text(json.dumps(offer));procs=[subprocess.Popen([sys.executable,str(SELF),'worker',str(race),task],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for task in ['racer1','racer2']];(race/'start').write_text('go')
 for proc in procs:
  stdout,stderr=proc.communicate(timeout=25);assert proc.returncode==0,(stdout.decode(),stderr.decode())
 rr=[json.loads((race/(task+'.json')).read_text()) for task in ['racer1','racer2']];assert sum(bool(authority(x)) for x in rr)==1,[x.get('state') for x in rr];results['two_os_processes_exactly_one_authority']=True
 results['race_states']=[r.get('state') for r in rr]
 results['source_sha256']=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
finally:os.chdir(oldcwd)
after={str(Path(k)):hashlib.sha256(Path(k).read_bytes()).hexdigest() if Path(k).exists() else None for k in before};assert before==after
results['protected_state_unchanged']=True
(OUT/'gateway-audit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False,indent=2))
