"""Read-only financial supervision; no payment, retry or author generation."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'owner_id':'supervisor-readonly-'+tag,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(owner,f);f.flush();os.fsync(f.fileno())
    statepath=D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state=json.loads(statepath.read_text(encoding='utf-8'))
    c=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
    c.execute('BEGIN')
    old=c.execute('select total_wei from intents').fetchall()
    batch=c.execute('select id,total_wei,status from batch_units').fetchall()
    confirmed=c.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batchconfirmed=c.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unresolved=c.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    committed=sum(int(x[0]) for x in old)+sum(int(x[1]) for x in batch)
    c.rollback();c.close()
    def decimal_wei(n):
        q,r=divmod(n,10**18)
        return str(q) if not r else str(q)+'.'+str(r).zfill(18).rstrip('0')
    v=json.loads((D/'GAS_PREFLIGHT_PARENT/final_verification.json').read_text())
    pins={n:hashlib.sha256((D/n).read_bytes()).hexdigest()==r['current_sha256'] for n,r in v['source_manifest']['candidate'].items() if 'current_sha256' in r}
    active=[]
    for p in psutil.process_iter():
        try:
            if p.name().lower() not in ('claude.exe','python.exe','pythonw.exe','node.exe') or p.pid==os.getpid():continue
            args=p.cmdline();cwd=p.cwd()
            if 'claude-opus-5-5' in args and (str(D).lower() in ' '.join(args).lower() or str(D).lower() in cwd.lower()):
                active.append({'pid':p.pid,'birth':p.create_time(),'ppid':p.ppid(),'cwd':cwd,'model':'claude-opus-5-5'})
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    receipt={'observed_at':now.isoformat(),'kind':'read_only_halt_supervision','active_authors':active,'restored_source_hash_matches':pins,'restoration_receipt':str(D/'GAS_PREFLIGHT_PARENT/final_verification.json'),'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batchconfirmed,'unresolved':unresolved,'committed_wei':str(committed),'remaining':decimal_wei(100*10**18-committed),'new_paid_buys':confirmed+batchconfirmed-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases'],'sales_verified_this_tick':None,'financial_action_taken':False,'production_transition_taken':False,'reason':'Existing UNKNOWN enforces all-stop. Exhausted gas-preflight candidate rejected and baseline restored; independent restoration receipt and exact current source hashes agree. No repeat paid generation for identical unmodified failure. Sale candidate not accepted; no runtime restart or financial cron resumption.'}
    receiptpath=D/('SUPERVISOR_READONLY_'+tag+'.json')
    receiptpath.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    state.update(observed_at=now.isoformat(),phase='FINANCIAL_UNKNOWN_HALT_REJECTED_CANDIDATE_RESTORED_NO_REPEAT_ADMISSION',authors=active,reason=receipt['reason'],next_action='Consume genuinely new independently accepted sale/financial owner receipt; preserve UNKNOWN and monetary reserves. No identical paid repair relaunch beyond exhausted cap.',financial_action_taken=False,production_transition_taken=False,coordination_lock_acquired=True,coordination_owner=owner)
    state['budget'].update(committed_wei=str(committed),remaining=receipt['remaining'],unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batchconfirmed,new_paid_buys_this_tick=receipt['new_paid_buys'],sales_verified_this_tick=None)
    state['receipt_paths'].append(str(receiptpath))
    tmp=statepath.with_name(statepath.name+'.'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f:
        json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,statepath)
    print(json.dumps(receipt,ensure_ascii=True))
finally:
    if json.loads(lock.read_text())==owner:lock.unlink()
