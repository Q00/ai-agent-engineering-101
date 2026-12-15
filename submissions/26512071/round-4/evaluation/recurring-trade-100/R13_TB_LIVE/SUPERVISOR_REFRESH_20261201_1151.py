"""Read-only coordination tick; never starts/stops services or financial work."""
import datetime, hashlib, json, os, sqlite3
from decimal import Decimal
from pathlib import Path
import psutil
D=Path(__file__).resolve().parent
R=D.parents[2]
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'pid':os.getpid(),'birth':psutil.Process().create_time(),'owner_id':'cron-readonly-refresh-'+tag}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
with os.fdopen(fd,'w') as f:
    json.dump(owner,f); f.flush(); os.fsync(f.fileno())
try:
    sp=D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state=json.loads(sp.read_text(encoding='utf-8'))
    actors=[]; authors=[]
    for p in psutil.process_iter():
        try:
            cwd=p.cwd(); args=p.cmdline(); name=p.name().lower()
            if str(R).lower() not in cwd.lower(): continue
            if name=='claude.exe' and '--model' in args:
                authors.append({'pid':p.pid,'birth':p.create_time(),'cwd':cwd,'model':args[args.index('--model')+1]})
            if 'python' in name and p.pid!=os.getpid():
                entries=[a for a in args if a.endswith('.py') and 'SUPERVISOR_REFRESH' not in a]
                if entries: actors.append({'pid':p.pid,'birth':p.create_time(),'parent_pid':p.ppid(),'cwd':cwd,'entry_files':entries})
        except (psutil.Error,OSError): pass
    dbpath=R/'.kit/recurring_trade_100_v1.sqlite3'
    db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)
    try:
        db.execute('BEGIN')
        committed=sum(int(v) for (v,) in db.execute('select total_wei from intents'))+sum(int(v) for (v,) in db.execute('select total_wei from batch_units'))
        confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
        batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
        unresolved=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    finally: db.close()
    prior=state.get('budget',{})
    budget={'committed_wei':str(committed),'remaining_wei':str(100*10**18-committed),'remaining':str(Decimal(100)-Decimal(committed)/Decimal(10**18)),'unresolved':unresolved,'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batch,'new_paid_buys_this_tick':confirmed+batch-prior.get('confirmed_purchase_intents',confirmed)-prior.get('confirmed_batch_purchases',batch),'sales_verified_this_tick':None}
    evidence={}
    for rel in ['CONTINUOUS_OPERATIONS.md','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_REFRESH_BEFORE.json','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt']:
        p=D/rel
        if p.exists(): evidence[rel]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'mtime':p.stat().st_mtime}
    reason=('No duplicate author: task-owned native Opus author is live.' if authors else 'Exact capped Opus correction already exited and was independently tested by preceding supervisor receipt; do not repeat paid generation. New parent-owned 11:51:59 readonly adoption preflight succeeds with financial flags false and an actor-refresh before receipt. Parent/source ownership is actively transitioning the readonly route; this consumer must not race that actor adoption. No ownership handoff to this consumer exists. Financial UNKNOWN remains unresolved; no purchase/reserve release/resume is permitted. Existing-stock sale publication remains blocked until fresh native proposal and official choose-P-or-HOLD plus sale gate acceptance. No new safe production transition is admitted in this tick.')
    phase='ACTIVE_AUTHOR_NO_DUPLICATE' if authors else 'PARENT_READONLY_ADOPTION_IN_PROGRESS_FINANCE_UNKNOWN_STOP'
    receipt={'schema':'continuous-supervisor-readonly/v1','observed_at':now.isoformat(),'owner':owner,'phase':phase,'actors':actors,'active_authors':authors,'evidence':evidence,'budget':budget,'reason':reason,'financial_db_sha256':hashlib.sha256(dbpath.read_bytes()).hexdigest(),'financial_action_taken':False,'production_transition_taken':False,'provider_call_taken':False,'sales_readback_performed':False}
    rp=D/('SUPERVISOR_REFRESH_'+tag+'.json')
    with rp.open('x',encoding='utf-8') as f: json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(),phase=phase,actors=actors,authors=authors,active_authors=authors,budget=budget,reason=reason,next_action='Consume exact parent readonly actor-adoption and fresh-native receipts when complete; preserve separate source ownership and UNKNOWN all-stop. No capped-author relaunch, financial retry or reserve release.',coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False)
    state['receipt_paths'].append(str(rp))
    tmp=D/('SUPERVISOR_STATE_'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f: json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,sp)
    print(json.dumps({'receipt':str(rp),'phase':phase,'budget':budget,'authors':authors,'actors':actors},indent=2))
finally:
    if json.loads(lock.read_text())==owner: lock.unlink()
