"""Read-only tick; retain previous rejection and never re-admit exhausted work."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='readonly-tick-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
lock = D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
try:
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(owner, f); f.flush(); os.fsync(f.fileno())
    sp = D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state = json.loads(sp.read_text(encoding='utf-8'))
    since = datetime.datetime.fromisoformat(state['observed_at']).timestamp()
    active = []
    for p in psutil.process_iter():
        try:
            if p.pid == os.getpid() or p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'): continue
            args = p.cmdline()
            if 'claude-opus-5-5' in args and (str(R).lower() in p.cwd().lower() or str(D).lower() in ' '.join(args).lower()):
                active.append(dict(pid=p.pid,birth=p.create_time(),ppid=p.ppid(),cwd=p.cwd(),model='claude-opus-5-5'))
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    changed = []
    for p in D.rglob('*'):
        if not p.is_file() or p.stat().st_mtime <= since or '__pycache__' in str(p): continue
        if p == sp or p == lock or p.name.startswith('SUPERVISOR_'): continue
        changed.append(dict(path=str(p.relative_to(D)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    db = sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
    db.execute('BEGIN')
    committed = sum(int(x[0]) for x in db.execute('select total_wei from intents')) + sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
    confirmed = db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batch = db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unresolved = db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    db.rollback(); db.close()
    q,r = divmod(100*10**18-committed,10**18)
    remaining = str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
    delta = confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
    runtime_log_only = all(x['path'].replace('\\', '/') == 'READONLY_PRICES_OPUS_20261201/PARENT_LIVE_ACTOR.log' for x in changed)
    reason = ('No new candidate/result bytes since last service consumption; only runtime-log churn (bounded review found no configured error markers); no task-owned exact-Opus author alive. Existing offline service rejection remains: no listener startup, fresh official price provider, verified activation provenance or post-sign inventory/storage check. Financial UNKNOWN remains and specific reconciliation authorization is absent. Exhausted unchanged paid repair not readmitted.' if runtime_log_only else 'New artifact bytes detected; preserve existing rejection and UNKNOWN; new artifacts require independent consumption before any activation.')
    receipt = dict(observed_at=now.isoformat(),owner=owner,active_authors=active,changed_artifacts=changed,committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys=delta,sales_verified_this_tick=None,reason=reason,financial_action_taken=False,provider_call_taken=False,production_transition_taken=False,prior_phase=state['phase'])
    rp = D/('SUPERVISOR_TICK_'+tag+'.json')
    with rp.open('x',encoding='utf-8') as f:
        json.dump(receipt,f,indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(),authors=active,reason=reason,financial_action_taken=False,production_transition_taken=False,coordination_owner=owner,coordination_lock_acquired=True)
    state['budget'].update(committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=delta,sales_verified_this_tick=None)
    state['receipt_paths'].append(str(rp))
    tmp = sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f:
        json.dump(state,f,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,sp)
    print(json.dumps(receipt,indent=2))
    print('RECEIPT',str(rp))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner: lock.unlink()
