"""Consume bounded terminal author evidence; never activate or transact."""
import datetime, hashlib, json, os, pathlib, sqlite3, subprocess
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
O=D/'GAS_PREFLIGHT_PARENT'
tag=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'consume-repair3-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(owner,f);f.flush();os.fsync(f.fileno())
 active=[]
 for p in psutil.process_iter():
  try:
   if p.pid==os.getpid() or p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'):continue
   a=p.cmdline();cwd=p.cwd()
   if 'claude-opus-5-5' in a and (str(D).lower() in cwd.lower() or str(D).lower() in ' '.join(a).lower()):
    active.append({'pid':p.pid,'birth':p.create_time(),'ppid':p.ppid(),'cwd':cwd,'model':'claude-opus-5-5'})
  except (psutil.NoSuchProcess,psutil.AccessDenied): pass
 statepath=D/'CONTINUOUS_SUPERVISOR_STATE.json'
 state=json.loads(statepath.read_text(encoding='utf-8'))
 result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'active_authors':active,'financial_action_taken':False,'production_transition_taken':False}
 if active:
  result['reason']='Owned author active; no duplicate work admitted.'
  phase='FINANCIAL_UNKNOWN_HALT_AUTHOR_ACTIVE'
 else:
  terminal=json.loads((O/'repair3_exit.json').read_text())
  before=json.loads((O/'repair3_before.json').read_text())
  after=json.loads((O/'repair3_after.json').read_text())
  delta=[p for p,h in before['protected'].items() if after['protected'].get(p)!=h]
  env=os.environ.copy();env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONUTF8']='1'
  argv=[str(R/'.venv/Scripts/python.exe'),'-m','unittest','test_repair3','-v']
  run=subprocess.run(argv,cwd=O/'rejected_candidate',env=env,capture_output=True,timeout=90)
  out=O/('supervisor_repair3_'+tag+'.stdout.txt');err=O/('supervisor_repair3_'+tag+'.stderr.txt')
  out.write_bytes(run.stdout);err.write_bytes(run.stderr)
  result.update(author_exit=terminal['exit_code'],actual_models=terminal['actual_models'],terminal_reason=terminal['results'][0]['subtype'],author_cost_usd=terminal['results'][0]['total_cost_usd'],test_argv=argv,test_exit=run.returncode,stdout=str(out),stderr=str(err),protected_delta=delta,db_unchanged_during_author=terminal['db_full_rows_unchanged'],candidate_source_hashes=terminal['source_hashes'],accepted=False)
  phase='FINANCIAL_UNKNOWN_HALT_REPAIR3_EXHAUSTED_NOT_ACCEPTED'
  result['reason']='Repair3 author exited at turn cap. Independent candidate test import fails (candidate nested loader resolves missing gas_budget_guard.py); no passing integrated acceptance. Production unchanged; no identical paid relaunch.'
 c=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True);c.execute('BEGIN')
 committed=sum(int(x[0]) for x in c.execute('select total_wei from intents'))+sum(int(x[0]) for x in c.execute('select total_wei from batch_units'))
 confirmed=c.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
 bc=c.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
 unresolved=c.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
 c.rollback();c.close()
 q,r=divmod(100*10**18-committed,10**18);remaining=str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
 new=confirmed+bc-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
 budget=dict(state['budget'],committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=bc,new_paid_buys_this_tick=new,sales_verified_this_tick=None)
 result['budget']=budget
 receipt=D/('SUPERVISOR_CONSUME_REPAIR3_'+tag+'.json');receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
 state.update(observed_at=result['observed_at'],phase=phase,authors=active,reason=result['reason'],next_action='Preserve UNKNOWN and original reserves; no resumption. Candidate harness/import and integrated acceptance remain unresolved; do not repeat exhausted identical paid repair. Consume genuinely new owner correction evidence.',budget=budget,financial_action_taken=False,production_transition_taken=False,coordination_owner=owner,coordination_lock_acquired=True)
 state['receipt_paths'].append(str(receipt))
 tmp=statepath.with_name(statepath.name+'.'+tag+'.tmp')
 with tmp.open('x',encoding='utf-8') as f:json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,statepath)
 print(json.dumps(result,ensure_ascii=True))
finally:
 if json.loads(lock.read_text())==owner:lock.unlink()
