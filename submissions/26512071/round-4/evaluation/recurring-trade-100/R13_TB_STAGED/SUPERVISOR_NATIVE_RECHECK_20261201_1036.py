"""Read-only offline acceptance tick; no provider, network or financial executor."""
import datetime,json,os,sqlite3,subprocess,hashlib
from decimal import Decimal
from pathlib import Path
import psutil
D=Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc); tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'pid':os.getpid(),'birth':psutil.Process().create_time(),'owner_id':'cron-native-recheck-'+tag}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
with os.fdopen(fd,'w')as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
try:
 out=D/('SUPERVISOR_NATIVE_RECHECK_'+tag);out.mkdir()
 state_path=D/'CONTINUOUS_SUPERVISOR_STATE.json';state=json.loads(state_path.read_text())
 active=[]
 for p in psutil.process_iter():
  try:
   if p.name().lower()=='claude.exe' and Path(p.cwd()).resolve()==R:
    a=p.cmdline()
    if '--model'in a:active.append({'pid':p.pid,'birth':p.create_time(),'cwd':p.cwd(),'model':a[a.index('--model')+1]})
  except(psutil.Error,OSError):pass
 paths=[S/n for n in ('native_offer_approval.py','native_candidate_evidence.py','test_native_candidate_evidence.py','test_parent_offer_rejection.py')]+[D/'decision_transport_launch.py']
 def hashes():return {str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
 before=hashes();tests=[]
 if not active:
  env=os.environ.copy();env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONUTF8']='1'
  command=[str(R/'.venv/Scripts/python.exe'),'-X','utf8','-m','unittest','-v','test_native_candidate_evidence','test_parent_offer_rejection','test_native_offer_approval']
  with(out/'offline-tests.txt').open('w',encoding='utf-8')as f:
   try:
    result=subprocess.run(command,cwd=S,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=150)
    tests.append({'argv':command,'exit_code':result.returncode,'log':str(out/'offline-tests.txt')})
   except subprocess.TimeoutExpired:tests.append({'argv':command,'status':'TIMEOUT','log':str(out/'offline-tests.txt')})
 after=hashes()
 db=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
 try:
  db.execute('BEGIN')
  committed=sum(int(x[0])for x in db.execute('select total_wei from intents'))+sum(int(x[0])for x in db.execute('select total_wei from batch_units'))
  confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
  batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
  unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
 finally:db.close()
 budget={'committed_wei':str(committed),'remaining_wei':str(100*10**18-committed),'remaining':str(Decimal(100)-Decimal(committed)/Decimal(10**18)),'unresolved':unknown,'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batch,'new_paid_buys_this_tick':confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],'sales_verified_this_tick':None}
 phase='AUTHOR_ACTIVE_NO_DUPLICATE'if active else 'NATIVE_REVISED_SOURCE_OFFLINE_RECHECK_NOT_ACTIVATED'
 reason='Active author preserved.'if active else 'Newer unconsumed source differs from prior rejection: exercised real offline candidate tests without paid generation. No genuine fresh native P/MarketAI selection or parent production acceptance established; UNKNOWN still forbids buying. Do not duplicate repair for the same unmodified failure.'
 receipt={'schema':'continuous-supervisor-readonly/v1','observed_at':now.isoformat(),'phase':phase,'owner':owner,'active_authors':active,'source_before':before,'source_after':after,'source_stable':before==after,'tests':tests,'budget':budget,'reason':reason,'production_transition_taken':False,'financial_action_taken':False,'provider_call_taken':False}
 rp=out/'receipt.json';rp.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 state.update(observed_at=now.isoformat(),phase=phase,authors=active,active_authors=active,budget=budget,reason=reason,next_action='Consume exact offline failures and source owner handoff; require unchanged-source combined acceptance and genuine original-native cost/alias/TTL provenance before any owned actor activation. Preserve UNKNOWN and paused buy cron.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
 state['receipt_paths'].append(str(rp));tmp=out/'state.tmp';tmp.write_text(json.dumps(state,indent=2),encoding='utf-8');os.replace(tmp,state_path)
 print(json.dumps(receipt,indent=2))
finally:
 if json.loads(lock.read_text())==owner:lock.unlink()
