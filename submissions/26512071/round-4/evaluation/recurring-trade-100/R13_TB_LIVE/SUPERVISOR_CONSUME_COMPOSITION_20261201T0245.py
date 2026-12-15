"""Consume exhausted author receipt and independently exercise saved fixture source; no finance/network market."""
import datetime, hashlib, json, os, pathlib, sqlite3, subprocess
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
W=D/'SALE_NATIVE_OPUS_20261201'
A=W/'production_composition_20261201T0240'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'consume-composition-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
 print('COORDINATION_BUSY_NO_TRANSITION'); raise SystemExit(0)
def save(p,obj):
 with p.open('x',encoding='utf-8') as f:
  json.dump(obj,f,indent=2); f.flush(); os.fsync(f.fileno())
try:
 with os.fdopen(fd,'w',encoding='utf-8') as f:
  json.dump(owner,f); f.flush(); os.fsync(f.fileno())
 for p in psutil.process_iter():
  try:
   if p.name().lower() in ('claude.exe','node.exe') and pathlib.Path(p.cwd()).resolve()==R and 'claude-opus-5-5' in p.cmdline():
    raise RuntimeError('owned_author_active_no_duplicate_or_source_consumption')
  except (psutil.NoSuchProcess,psutil.AccessDenied): pass
 result=json.loads((A/'result.json').read_text(encoding='utf-8'))
 exit_receipt=json.loads((A/'EXIT.json').read_text(encoding='utf-8'))
 assert exit_receipt['init_model']=='claude-opus-5-5'
 O=D/('SUPERVISOR_COMPOSITION_ACCEPTANCE_'+tag); O.mkdir()
 paths=list(W.glob('*.py'))+[R/'.kit/recurring_trade_100_v1.sqlite3']
 before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
 mods=['test_sale_service','test_sale_service_slices','test_sale_native','test_boundary_ownership','test_boundary_toolbox','test_hermes_correction','test_service_composition','test_parent_adapter']
 argv=[str(R/'.venv/Scripts/python.exe'),'-X','utf8','-m','unittest','-v']+mods
 env=os.environ.copy(); env['PYTHONPATH']=str(R)+os.pathsep+str(W)+os.pathsep+str(D); env['PYTHONNOUSERSITE']='1'; env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env['PATH']
 with (O/'tests.stdout.txt').open('wb') as out,(O/'tests.stderr.txt').open('wb') as err:
  run=subprocess.run(argv,cwd=W,env=env,stdout=out,stderr=err,timeout=150)
 after={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
 db=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True); db.execute('BEGIN')
 committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
 confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
 batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
 unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
 db.rollback();db.close()
 q,r=divmod(100*10**18-committed,10**18); remaining=str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
 state_path=D/'CONTINUOUS_SUPERVISOR_STATE.json'; state=json.loads(state_path.read_text(encoding='utf-8'))
 new=confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
 receipt={'observed_at':now.isoformat(),'author_exit':exit_receipt,'author_terminal_reason':result.get('terminal_reason'),'author_cost_usd':result.get('total_cost_usd'),'author_success':not result.get('is_error',True),'argv':argv,'test_exit_code':run.returncode,'fixture_only':True,'source_and_ledger_unchanged':before==after,'changed_paths':[p for p in before if before[p]!=after[p]],'source_hashes':after,'new_paid_buys':new,'confirmed_buys':confirmed+batch,'unresolved':unknown,'remaining':remaining,'sales_verified_this_tick':None,'financial_action_taken':False,'production_transition_taken':False,'provider_call_taken':False,'blockers':['Author max-turn cap exhausted: no repeat paid generation on same task without renewed admission.','Fresh authenticated native price seal/generation and parent production activation remain separate unverified gates.','Existing financial UNKNOWN blocks purchases; no release authorization.']}
 save(O/'receipt.json',receipt)
 state.update(observed_at=now.isoformat(),authors=[],phase='COMPOSITION_SOURCE_TESTED_AUTHOR_CAP_EXHAUSTED' if run.returncode==0 else 'COMPOSITION_INDEPENDENT_TEST_FAILED_AUTHOR_CAP_EXHAUSTED',reason='Exact Opus exited error_max_turns; saved bytes independently tested. No repeated paid author admission, no activation or finance. See exact receipt.',next_action='Consume independent saved-source receipt; continue only genuinely new bounded price/activation gate within verified authority. Do not repeat exhausted composition author or clear financial UNKNOWN.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
 state['receipt_paths'].append(str(O/'receipt.json'))
 state['budget'].update(committed_wei=str(committed),remaining=remaining,unresolved=unknown,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=new,sales_verified_this_tick=None)
 tmp=state_path.with_name(state_path.name+'.'+tag+'.tmp');save(tmp,state);os.replace(tmp,state_path)
 print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_hashes','argv')})); print('RECEIPT='+str(O/'receipt.json'))
finally:
 if lock.exists() and json.loads(lock.read_text(encoding='utf-8'))==owner: lock.unlink()
