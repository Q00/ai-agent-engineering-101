"""Consume newly delivered read-only evidence without financial activation."""
import datetime, hashlib, json, os, pathlib, sqlite3, subprocess
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
tag=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'consume-new-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION');raise SystemExit(0)
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(owner,f);f.flush();os.fsync(f.fileno())
 sp=D/'CONTINUOUS_SUPERVISOR_STATE.json';state=json.loads(sp.read_text(encoding='utf-8'))
 active=[]
 for p in psutil.process_iter():
  try:
   if p.pid==os.getpid() or p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'):continue
   a=p.cmdline();cwd=p.cwd()
   if 'claude-opus-5-5' in a and (str(R).lower() in cwd.lower() or str(D).lower() in ' '.join(a).lower()):active.append({'pid':p.pid,'birth':p.create_time(),'cwd':cwd,'ppid':p.ppid(),'model':'claude-opus-5-5'})
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'active_authors':active,'financial_action_taken':False,'production_transition_taken':False}
 if not active:
  evidence=D/'GAS_PREFLIGHT_PARENT/parent_repair'
  receipt=json.loads((evidence/'PARENT_FINAL_ACCEPTANCE.json').read_text())
  pins={n:hashlib.sha256((evidence/n).read_bytes()).hexdigest()==h for n,h in receipt['candidate_sha256'].items()}
  result['financial_candidate']={'receipt':str(evidence/'PARENT_FINAL_ACCEPTANCE.json'),'candidate_hash_matches':pins,'reported_runs':receipt['runs'],'deployed':receipt['deployed'],'production_core_restored':receipt['production_core_restored'],'authorship':receipt['authorship'],'scope':'offline candidate only; does not reconcile original UNKNOWN'}
  env=os.environ.copy();env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONUTF8']='1'
  run=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-B','-m','unittest','test_check_unit_cost','-v'],cwd=D/'COST_PROOF',env=env,capture_output=True,timeout=45)
  out=D/('SUPERVISOR_COST_TEST_'+tag+'.txt');out.write_bytes(run.stdout+b'\n'+run.stderr)
  result['cost_test']={'exit_code':run.returncode,'output':str(out),'scope':'local cross-record consistency only; not supplier authenticity or storage-inclusive cost'}
  result['cost_parent_receipt']=json.loads((D/'COST_PROOF/PARENT_VERIFICATION.json').read_text())
 c=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True);c.execute('BEGIN')
 committed=sum(int(x[0]) for x in c.execute('select total_wei from intents'))+sum(int(x[0]) for x in c.execute('select total_wei from batch_units'))
 confirmed=c.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
 bc=c.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
 unresolved=c.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
 c.rollback();c.close()
 q,r=divmod(100*10**18-committed,10**18);remaining=str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
 budget=dict(state['budget'],committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=bc,new_paid_buys_this_tick=confirmed+bc-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],sales_verified_this_tick=None)
 reason='New parent-corrected financial candidate and cost evidence consumed. Candidate source hashes checked; independent read-only cost regression executed. Original UNKNOWN remains unresolved, so no financial activation, reserve release or retry. Cost proof is local consistency only, not sale release authority. No duplicate or identical exhausted paid repair admitted.' if not active else 'Owned exact Opus author active; status only, no duplicate work.'
 result.update(budget=budget,reason=reason)
 rp=D/('SUPERVISOR_CONSUME_NEW_'+tag+'.json');rp.write_text(json.dumps(result,indent=2),encoding='utf-8')
 state.update(observed_at=result['observed_at'],phase='FINANCIAL_UNKNOWN_HALT_NEW_OFFLINE_EVIDENCE_CONSUMED' if not active else 'OWNED_AUTHOR_ACTIVE',authors=active,budget=budget,reason=reason,next_action='Require exact original request/payment/chain reconciliation before any financial resumption. Sale remains blocked pending authentic cost and native sale-composition proof; preserve maintenance. Consume distinct new evidence without repeating exhausted paid generation.',financial_action_taken=False,production_transition_taken=False,coordination_lock_acquired=True,coordination_owner=owner)
 state['receipt_paths'].append(str(rp))
 tmp=sp.with_name(sp.name+'.'+tag+'.tmp')
 with tmp.open('x',encoding='utf-8') as f:json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,sp)
 print(json.dumps(result,ensure_ascii=True))
finally:
 if json.loads(lock.read_text())==owner:lock.unlink()
