"""Read-only custody checkpoint: never races an observed active source writer."""
import datetime, hashlib, json, os, sqlite3
from decimal import Decimal
from pathlib import Path
import psutil
D=Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'pid':os.getpid(),'birth':psutil.Process().create_time(),'owner_id':'cron-source-custody-'+tag}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
with os.fdopen(fd,'w',encoding='utf-8') as f:
    json.dump(owner,f); f.flush(); os.fsync(f.fileno())
try:
    state_path=D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state=json.loads(state_path.read_text(encoding='utf-8'))
    evidence=[]
    for n in ['native_offer_approval.py','native_offer_approval_client.py','test_native_candidate_evidence.py','test_native_offer_approval.py','completion_receipts/boot_composition/PARENT_CLIENT_PREPARE_RED.txt','completion_receipts/boot_composition/PARENT_DURABLE_ROOT_RED.txt']:
        p=S/n
        evidence.append({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'modified_at':datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat()})
    active=[]; actors=[]
    for p in psutil.process_iter():
        try:
            if Path(p.cwd()).resolve()!=R: continue
            a=p.cmdline()
            if p.name().lower()=='claude.exe' and '--model' in a:
                active.append({'pid':p.pid,'birth':p.create_time(),'cwd':p.cwd(),'model':a[a.index('--model')+1]})
            if any(x.endswith('PARENT_HOLD_LAUNCH.py') for x in a):
                actors.append({'pid':p.pid,'birth':p.create_time(),'parent_pid':p.ppid(),'cwd':p.cwd(),'entrypoint':'PARENT_HOLD_LAUNCH.py'})
        except (psutil.Error,OSError): pass
    db=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
    try:
        db.execute('BEGIN')
        committed=sum(int(x[0]) for x in db.execute('select total_wei from intents'))+sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
        confirmed=db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
        batch=db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
        unknown=db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    finally: db.close()
    budget={'committed_wei':str(committed),'remaining_wei':str(100*10**18-committed),'remaining':str(Decimal(100)-Decimal(committed)/Decimal(10**18)),'unresolved':unknown,'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batch,'new_paid_buys_this_tick':confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],'sales_verified_this_tick':None}
    reason='No task-owned exact-model CLI currently alive, but parent source custody is actively changing: native offer/client/tests and new parent RED receipts changed during this invocation (02:01-02:04 UTC), after the previous 02:00 unstable-source test. Do not duplicate the parent writer, launch paid repair, overwrite source, or mistake its unfinished RED receipts for a stable handoff. Read-only ledger refreshed; UNKNOWN remains, no reserve release or financial retry. No production activation accepted.'
    receipt={'schema':'continuous-supervisor-readonly/v1','observed_at':now.isoformat(),'phase':'PARENT_SOURCE_REPAIR_IN_PROGRESS_NO_DUPLICATE','owner':owner,'active_authors':active,'actors':actors,'source_custody_evidence':evidence,'budget':budget,'reason':reason,'production_transition_taken':False,'financial_action_taken':False,'provider_call_taken':False}
    rp=D/('SUPERVISOR_SOURCE_CUSTODY_'+tag+'.json')
    rp.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    state.update(observed_at=now.isoformat(),phase=receipt['phase'],reason=reason,active_authors=active,authors=active,actors=actors,budget=budget,next_action='Consume parent exact stable-source handoff and combined acceptance after its active repair; preserve paused purchasing/UNKNOWN and all source custody. No duplicate paid repair for unfinished parent work.',coordination_owner=owner,coordination_lock_acquired=True,production_transition_taken=False,financial_action_taken=False)
    state['receipt_paths'].append(str(rp))
    tmp=D/('SUPERVISOR_STATE_'+tag+'.tmp')
    tmp.write_text(json.dumps(state,indent=2),encoding='utf-8'); os.replace(tmp,state_path)
    print(json.dumps({'receipt':str(rp),'phase':receipt['phase'],'budget':budget,'active_authors':active,'actors':actors},indent=2))
finally:
    if json.loads(lock.read_text(encoding='utf-8'))==owner: lock.unlink()
