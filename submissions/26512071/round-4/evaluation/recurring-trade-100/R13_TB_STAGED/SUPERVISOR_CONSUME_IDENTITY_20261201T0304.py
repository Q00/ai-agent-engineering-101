"""Consume the new identity-mode result; no production, provider or payment calls."""
import datetime, hashlib, json, os, pathlib, sqlite3, subprocess
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'consume-identity-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f:
  json.dump(owner,f);f.flush();os.fsync(f.fileno())
 statepath=D/'CONTINUOUS_SUPERVISOR_STATE.json'
 state=json.loads(statepath.read_text(encoding='utf-8'))
 authors=[];actors=[]
 for p in psutil.process_iter():
  try:
   if p.pid==os.getpid():continue
   name=p.name().lower()
   if name not in ('claude.exe','node.exe','python.exe','pythonw.exe'):continue
   cwd=pathlib.Path(p.cwd()).resolve();argv=p.cmdline()
   if not (cwd==R or R in cwd.parents):continue
   if name in ('claude.exe','node.exe') and any(a=='claude-opus-5-5' or a=='--model=claude-opus-5-5' for a in argv):
    authors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd),'parent_pid':p.ppid()})
   if any('PARENT_HOLD_LAUNCH.py' in a for a in argv):
    actors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd),'parent_pid':p.ppid(),'entrypoint':'PARENT_HOLD_LAUNCH.py'})
  except (psutil.Error,OSError):pass
 receipt={'observed_at':now.isoformat(),'authors':authors,'actors':actors,'provider_call_taken':False,'financial_action_taken':False,'production_transition_taken':False}
 outdir=D/('SUPERVISOR_IDENTITY_CONSUME_'+tag);outdir.mkdir()
 if authors:
  receipt.update(reason='Owned author alive; no duplicate or competing tests.',phase='AUTHOR_ACTIVE')
 else:
  ref=S/'completion_receipts/hold_identity_dispatch/PARENT_INDEPENDENT_RESULT.json'
  prior=json.loads(ref.read_text(encoding='utf-8'))
  verdict=S/'completion_receipts/hold_identity_dispatch/PARENT_VERDICT.ko.md'
  hashes={name:hashlib.sha256((S/name).read_bytes()).hexdigest() for name in prior['source_hashes']}
  if hashes!=prior['source_hashes']:raise RuntimeError('Source changed since parent acceptance; do not execute stale receipt')
  dbpath=R/'.kit/recurring_trade_100_v1.sqlite3'
  before=hashlib.sha256(dbpath.read_bytes()).hexdigest()
  db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True);db.execute('BEGIN')
  committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
  confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
  batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
  unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
  db.rollback();db.close()
  env=os.environ.copy();env.pop('PYTHONHOME',None);env['PYTHONPATH']=str(R);env['PYTHONNOUSERSITE']='1';env['PYTHONIOENCODING']='utf-8';env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
  with (outdir/'tests.txt').open('xb') as log:
   done=subprocess.run(prior['argv'],cwd=S,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  after=hashlib.sha256(dbpath.read_bytes()).hexdigest()
  post={name:hashlib.sha256((S/name).read_bytes()).hexdigest() for name in hashes}
  from decimal import Decimal
  remaining=str(Decimal(100)-Decimal(committed)/Decimal(10**18))
  new=confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
  receipt.update(phase='IDENTITY_CANDIDATE_TESTED_FULL_CHAIN_UNPROVEN',acceptance_reference=str(ref),verdict_reference=str(verdict),source_hashes=hashes,source_unchanged=post==hashes,test_exit=done.returncode,test_log=str(outdir/'tests.txt'),ledger_unchanged=before==after,new_paid_buys=new,total_confirmed_buys=confirmed+batch,unresolved=unknown,remaining=remaining,sales_verified_this_tick=None,reason='New candidate preserves HOLD method identities in isolated tests, but actual install->HTTP->forge_runner->HTTP signer JWT/rollback chain and real held-row negatives remain unproved. Existing parent rejection consumed; no repeated paid author on identical capped failure.',next_action='Retain candidate uninstalled; await genuinely new full-chain proof or separately bounded changed repair. UNKNOWN reserve release remains unauthorized.')
  if done.returncode or before!=after or post!=hashes:receipt['phase']='INDEPENDENT_VERIFICATION_FAILED'
  state['budget'].update(committed_wei=str(committed),remaining=remaining,unresolved=unknown,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=new,sales_verified_this_tick=None)
 state.update(observed_at=now.isoformat(),phase=receipt['phase'],authors=authors,actors=actors,reason=receipt['reason'],next_action=receipt.get('next_action','Consume actual author receipt after exit.'),coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
 output=outdir/'receipt.json'
 with output.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
 state['receipt_paths'].append(str(output))
 tmp=statepath.with_name(statepath.name+'.'+tag+'.tmp')
 with tmp.open('x',encoding='utf-8') as f:json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,statepath)
 print(json.dumps(receipt))
finally:
 if lock.exists() and json.loads(lock.read_text(encoding='utf-8'))==owner:lock.unlink()
