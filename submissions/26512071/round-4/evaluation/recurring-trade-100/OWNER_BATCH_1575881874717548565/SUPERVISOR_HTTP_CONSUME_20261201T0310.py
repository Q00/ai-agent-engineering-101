"""Independent isolated full HTTP acceptance; no production activation or financial writes."""
import datetime,hashlib,json,os,pathlib,sqlite3,subprocess
from decimal import Decimal
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'http-consume-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
 authors=[];actors=[]
 for p in psutil.process_iter():
  try:
   if p.pid==os.getpid():continue
   if p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'):continue
   cwd=pathlib.Path(p.cwd()).resolve();argv=p.cmdline()
   if not (cwd==R or R in cwd.parents):continue
   if p.name().lower() in ('claude.exe','node.exe') and any('claude-opus-5-5' in a for a in argv):authors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd)})
   if any('PARENT_HOLD_LAUNCH.py' in a for a in argv):actors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd),'parent_pid':p.ppid(),'entrypoint':'PARENT_HOLD_LAUNCH.py'})
  except (psutil.Error,OSError):pass
 outdir=D/('SUPERVISOR_HTTP_CONSUME_'+tag);outdir.mkdir()
 receipt={'observed_at':now.isoformat(),'authors':authors,'actors':actors,'provider_call_taken':False,'financial_action_taken':False,'production_transition_taken':False}
 statepath=D/'CONTINUOUS_SUPERVISOR_STATE.json'
 state=json.loads(statepath.read_text(encoding='utf-8'))
 if authors:
  receipt.update(phase='AUTHOR_ACTIVE',reason='Matching actual author alive; no duplicate launch or competing tests.',next_action='Consume terminal author receipt after actual exit.')
 else:
  files=['candidate_hold_maintenance.py','sale_service.py','probe_real_hold_admission.py','test_hold_identity_dispatch.py','test_parent_hold_http.py']
  hashes={n:hashlib.sha256((S/n).read_bytes()).hexdigest() for n in files}
  dbpath=R/'.kit/recurring_trade_100_v1.sqlite3'
  dbhash=hashlib.sha256(dbpath.read_bytes()).hexdigest()
  db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True);db.execute('BEGIN')
  committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
  confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
  batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
  unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
  db.rollback();db.close()
  modules=['test_parent_hold_http','probe_real_hold_admission','test_hold_identity_dispatch','test_sale_service','test_sale_native','test_sale_service_slices','test_service_composition','test_parent_adapter','test_boundary_toolbox','test_boundary_ownership','test_hermes_correction']
  argv=[str(R/'.venv/Scripts/python.exe'),'-m','unittest',*modules,'-v']
  env=os.environ.copy();env.pop('PYTHONHOME',None);env['PYTHONPATH']=str(R);env['PYTHONNOUSERSITE']='1';env['PYTHONIOENCODING']='utf-8';env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
  with (outdir/'tests.txt').open('xb') as log:
   try:code=subprocess.run(argv,cwd=S,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180).returncode
   except subprocess.TimeoutExpired:code='TIMEOUT'
  same_sources=hashes=={n:hashlib.sha256((S/n).read_bytes()).hexdigest() for n in files}
  same_db=dbhash==hashlib.sha256(dbpath.read_bytes()).hexdigest()
  passed=code==0 and same_sources and same_db
  receipt.update(phase='HTTP_CHAIN_VERIFIED_HELD_DB_NEGATIVES_PENDING' if passed else 'HTTP_ACCEPTANCE_FAILED_OR_SOURCE_CHURN',argv=argv,test_exit=code,test_log=str(outdir/'tests.txt'),source_hashes=hashes,source_unchanged=same_sources,ledger_unchanged=same_db,total_confirmed_buys=confirmed+batch,new_paid_buys=confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],unresolved=unknown,remaining=str(Decimal(100)-Decimal(committed)/Decimal(10**18)),sales_verified_this_tick=None,production_ready=False,reason='Independent actual installer->HTTP A2A->official runner->SDK signer->rollback fixture executed. Real held-table row, arbitrary allowed-capability JWT and expiry negatives at this exact composition still require independent acceptance; no deployment or financial retry.' if passed else 'Test failure, timeout or concurrent candidate source drift; preserve failed receipt and leave runtime unchanged.',next_action='Consume exact new counterexamples at actual installed HTTP/signer seam, preserving current source owner. No repeated paid generation for unchanged prior failure; UNKNOWN release still unauthorized.')
  state['budget'].update(committed_wei=str(committed),remaining=receipt['remaining'],unresolved=unknown,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=receipt['new_paid_buys'],sales_verified_this_tick=None)
 receiptpath=outdir/'receipt.json'
 with receiptpath.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
 state.update(observed_at=now.isoformat(),phase=receipt['phase'],authors=authors,actors=actors,reason=receipt['reason'],next_action=receipt['next_action'],coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
 state['receipt_paths'].append(str(receiptpath))
 tmp=statepath.with_name(statepath.name+'.'+tag+'.tmp')
 with tmp.open('x',encoding='utf-8') as f:json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,statepath)
 print(json.dumps(receipt))
finally:
 if lock.exists() and json.loads(lock.read_text(encoding='utf-8'))==owner:lock.unlink()
