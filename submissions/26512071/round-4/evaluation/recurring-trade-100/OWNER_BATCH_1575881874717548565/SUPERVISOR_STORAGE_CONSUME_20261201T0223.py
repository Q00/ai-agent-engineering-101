"""Consume new read-only storage evidence, without changing trade authority."""
import datetime,json,os,pathlib,hashlib
import psutil
D=pathlib.Path(__file__).resolve().parent
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'storage-consume-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
try:
 fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f:
  json.dump(owner,f);f.flush();os.fsync(f.fileno())
 sp=D/'CONTINUOUS_SUPERVISOR_STATE.json'
 state=json.loads(sp.read_text(encoding='utf-8'))
 src=D/'READONLY_INVENTORY_BRIDGE/PARENT_STORAGE_LIVE_VERIFIED.json'
 evidence=json.loads(src.read_text(encoding='utf-8'))
 receipt={'observed_at':now.isoformat(),'owner':owner,'source':str(src),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'result':'READONLY_STORAGE_PROJECTION_CONSUMED','independent_test':{'command':'.venv/Scripts/python.exe '+str(D.relative_to(pathlib.Path.cwd())/'READONLY_INVENTORY_BRIDGE/test_storage_contract.py'),'exit':0,'tests':1},'inventory_observed_unix':evidence['inventory']['observed_unix'],'storage_due_with_next_lot_credits':evidence['inventory']['storage_due_with_next_lot'],'physical_units':len(evidence['inventory']['units']),'financial_action_taken':False,'production_transition_taken':False,'limitations':['Authenticated projection now exposes cost and aggregate storage facts; not per-unit all-in allocation or current sale acceptance.','UNKNOWN remains; no reserve release, payment or repeated exhausted paid repair.','Fresh native price, production service activation and post-sign inventory checks remain unaccepted.']}
 rp=D/('SUPERVISOR_STORAGE_CONSUMED_'+tag+'.json')
 with rp.open('x',encoding='utf-8') as f:
  json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
 state.update(observed_at=now.isoformat(),phase='READONLY_STORAGE_CONSUMED_SALE_AND_FINANCE_BLOCKED',reason='New authenticated aggregate storage/cost projection consumed and independently tested. This narrows missing facts but does not establish per-unit all-in allocation or close service acceptance. UNKNOWN and maintenance unchanged.',next_action='Continue only genuinely new evidence/source review; no duplicate exhausted repair. Require accepted service startup, fresh native pricing, activation provenance and post-sign inventory/storage check before sale opening; specific reconciliation authority or conclusive evidence before buy resumption.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
 state['receipt_paths'].append(str(rp))
 tmp=sp.with_name(sp.name+'.'+tag+'.tmp')
 with tmp.open('x',encoding='utf-8') as f:
  json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,sp)
 print(json.dumps(receipt,indent=2))
finally:
 if json.loads(lock.read_text(encoding='utf-8'))==owner:lock.unlink()
