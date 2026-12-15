"""Read-only delta admission; never repeats exhausted author or financial actions."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'delta-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
def exclusive(p,obj):
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=2);f.flush();os.fsync(f.fileno())
try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(owner,f);f.flush();os.fsync(f.fileno())
    state_path=D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state=json.loads(state_path.read_text(encoding='utf-8'))
    prior_path=pathlib.Path(state['receipt_paths'][-1])
    prior=json.loads(prior_path.read_text(encoding='utf-8'))
    reference=prior if 'source_hashes' in prior else json.loads(pathlib.Path(prior['acceptance_reference']).read_text(encoding='utf-8'))
    changed=[]
    for path,expected in reference['source_hashes'].items():
        p=pathlib.Path(path)
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
            changed.append(path)
    authors=[];actors=[]
    for p in psutil.process_iter():
        try:
            if p.pid==os.getpid():continue
            name=p.name().lower()
            if name not in ('claude.exe','node.exe','python.exe','pythonw.exe'):continue
            cwd=pathlib.Path(p.cwd()).resolve();argv=p.cmdline()
            if cwd!=R:continue
            if name in ('claude.exe','node.exe') and 'claude-opus-5-5' in argv:
                authors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd),'exact_model':True})
            elif any('decision_transport_launch.py' in a or 'agent_kit.py' in a for a in argv):
                actors.append({'pid':p.pid,'birth':p.create_time(),'cwd':str(cwd),'parent_pid':p.ppid()})
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    dbpath=R/'.kit/recurring_trade_100_v1.sqlite3'
    before=hashlib.sha256(dbpath.read_bytes()).hexdigest()
    db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True);db.execute('BEGIN')
    committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
    confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    db.rollback();db.close()
    q,r=divmod(100*10**18-committed,10**18)
    remaining=str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
    new=confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
    reason=('Live owned author: no duplicate admission.' if authors else 'No owned author; exact saved acceptance sources unchanged and composition author cap exhausted. Repeating paid generation on identical failure prohibited; independent rejection retained.')
    if changed:reason='Acceptance source delta found; requires independent review before any activation.'
    receipt={'observed_at':now.isoformat(),'acceptance_reference':str(prior_path if 'source_hashes' in prior else prior['acceptance_reference']),'source_deltas':changed,'authors':authors,'actors':actors,'new_paid_buys':new,'total_confirmed_buys':confirmed+batch,'unresolved':unknown,'remaining':remaining,'sales_verified_this_tick':None,'ledger_unchanged':before==hashlib.sha256(dbpath.read_bytes()).hexdigest(),'reason':reason,'financial_blocker':'Existing UNKNOWN; disputed reserve release remains unauthorized.','production_transition_taken':False,'provider_call_taken':False,'financial_action_taken':False}
    out=D/('SUPERVISOR_DELTA_'+tag+'.json');exclusive(out,receipt)
    state.update(observed_at=now.isoformat(),authors=authors,phase='AUTHOR_ACTIVE' if authors else 'UNCHANGED_REJECTED_SOURCE_NO_REPEAT_ADMISSION',reason=reason,next_action='Await genuinely new source/evidence or renewed bounded author admission; retain UNKNOWN all-stop and public maintenance.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
    state['receipt_paths'].append(str(out))
    state['budget'].update(committed_wei=str(committed),remaining=remaining,unresolved=unknown,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=new,sales_verified_this_tick=None)
    tmp=state_path.with_name(state_path.name+'.'+tag+'.tmp');exclusive(tmp,state);os.replace(tmp,state_path)
    print(json.dumps(receipt));print('RECEIPT='+str(out))
finally:
    if lock.exists() and json.loads(lock.read_text(encoding='utf-8'))==owner:lock.unlink()
