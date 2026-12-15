"""Independent offline receipt consumption. No provider or financial execution."""
import datetime, hashlib, json, os, sqlite3, subprocess
from decimal import Decimal
from pathlib import Path
import psutil
D=Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'pid':os.getpid(),'birth':psutil.Process().create_time(),'owner_id':'cron-hmc-acceptance-'+tag}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
with os.fdopen(fd,'w') as f: json.dump(owner,f);f.flush();os.fsync(f.fileno())
try:
 out=D/('SUPERVISOR_HMC_ACCEPTANCE_'+tag);out.mkdir()
 state_path=D/'CONTINUOUS_SUPERVISOR_STATE.json'
 state=json.loads(state_path.read_text())
 active=[]
 for p in psutil.process_iter():
  try:
   if p.name().lower()=='claude.exe' and 'agent-course-round4' in p.cwd() and '--model' in p.cmdline():
    a=p.cmdline();active.append({'pid':p.pid,'birth':p.create_time(),'cwd':p.cwd(),'model':a[a.index('--model')+1]})
  except (psutil.Error,OSError): pass
 source=[S/n for n in ('native_candidate_evidence.py','native_stage_worker.py','test_native_candidate_evidence.py','native_offer_approval.py')]
 def hashes(): return {str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source}
 before=hashes()
 author_path=Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/native_hmc_stage_author_1796092592241741300/exit.json')
 author=json.loads(author_path.read_text())
 combined_path=S/'completion_receipts/boot_composition/PARENT_HMC_WORKER_FINAL_COUNTS.json'
 combined=json.loads(combined_path.read_text())
 tests=[]
 if not active:
  env=os.environ.copy();env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONUTF8']='1'
  cmd=[str(R/'.venv/Scripts/python.exe'),'-X','utf8','-s','-m','unittest','-v','test_native_candidate_evidence','test_parent_offer_rejection']
  with (out/'independent-offline-tests.txt').open('w',encoding='utf-8') as f:
   try:
    run=subprocess.run(cmd,cwd=S,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=150)
    tests.append({'argv':cmd,'exit_code':run.returncode,'log':str(out/'independent-offline-tests.txt')})
   except subprocess.TimeoutExpired: tests.append({'argv':cmd,'status':'TIMEOUT','log':str(out/'independent-offline-tests.txt')})
 after=hashes()
 db=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
 try:
  db.execute('BEGIN')
  committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
  confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
  batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
  unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
 finally: db.close()
 budget={'committed_wei':str(committed),'remaining_wei':str(100*10**18-committed),'remaining':str(Decimal(100)-Decimal(committed)/Decimal(10**18)),'unresolved':unknown,'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batch,'new_paid_buys_this_tick':confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],'sales_verified_this_tick':None}
 reason='Consumed exact Opus terminal receipt and newer parent combined receipt; independently exercised corrected actual-HOLD private native staging without model calls. This is offline acceptance only. No production ownership handoff/accepted route activation is present in the latest operations document; parent is concurrently producing final acceptance artifacts. Preserve separate source ownership, original HMC, financial UNKNOWN and paused buying. Do not relaunch the expressly capped author or activate source solely on test success.'
 phase='ACTIVE_AUTHOR_NO_DUPLICATE' if active else 'HMC_PRIVATE_STAGE_INDEPENDENT_ACCEPTANCE_NOT_ACTIVATED'
 receipt={'schema':'continuous-supervisor-readonly/v1','observed_at':now.isoformat(),'owner':owner,'phase':phase,'active_authors':active,'author_receipt':str(author_path),'author_terminal':author,'combined_receipt':str(combined_path),'combined_green':combined.get('green'),'source_before':before,'source_after':after,'source_stable':before==after,'tests':tests,'budget':budget,'reason':reason,'financial_action_taken':False,'production_transition_taken':False,'provider_call_taken':False}
 rp=out/'receipt.json';rp.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 state.update(observed_at=now.isoformat(),phase=phase,authors=active,active_authors=active,budget=budget,reason=reason,next_action='Source owner must consume independent corrected-HOLD test receipt, bind exact accepted source/route approvals and perform ownership-checked actor adoption before fresh native prepare/official choose-P-or-HOLD. Preserve no-new-finance UNKNOWN stop; do not renew or clear any liability.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False,author_terminal_receipt=str(author_path),author_terminal=author)
 state['receipt_paths'].append(str(rp))
 temp=out/'state.tmp';temp.write_text(json.dumps(state,indent=2),encoding='utf-8');os.replace(temp,state_path)
 print(json.dumps({'receipt':str(rp),'phase':phase,'tests':tests,'source_stable':before==after,'budget':budget},indent=2))
finally:
 if json.loads(lock.read_text())==owner: lock.unlink()
