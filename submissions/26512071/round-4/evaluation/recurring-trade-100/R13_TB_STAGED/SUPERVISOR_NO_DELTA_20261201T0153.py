"""Local read-only continuation receipt; no financial or model capability."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='no-delta-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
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
                active.append(dict(pid=p.pid, birth=p.create_time(), ppid=p.ppid(), cwd=p.cwd(), model='claude-opus-5-5'))
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    changed = []
    for p in D.rglob('*'):
        if not p.is_file() or p.stat().st_mtime <= since or '__pycache__' in str(p): continue
        if p == sp or p == lock or p == pathlib.Path(__file__).resolve() or p.name.startswith('SUPERVISOR_'): continue
        changed.append(dict(path=str(p.relative_to(D)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    db = sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro', uri=True)
    db.execute('BEGIN')
    committed = sum(int(x[0]) for x in db.execute('select total_wei from intents')) + sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
    confirmed = db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batch = db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unresolved = db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    db.rollback(); db.close()
    q, r = divmod(100*10**18-committed, 10**18)
    remaining = str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
    delta = confirmed+batch-state['budget']['confirmed_purchase_intents']-state['budget']['confirmed_batch_purchases']
    reason = 'No new accepted owner/source evidence since supplier-binding consumption. Only actor-log churn observed; no error markers in bounded review. Existing separate UNKNOWN remains unresolved and specific release authorization is absent. Current-unit storage allocation, current-grade demand and native sale composition remain unverified. Exhausted identical paid repair is not readmitted.'
    receipt = dict(observed_at=now.isoformat(), owner=owner, active_authors=active, changed_artifacts=changed, committed_wei=str(committed), remaining=remaining, unresolved=unresolved, confirmed_purchase_intents=confirmed, confirmed_batch_purchases=batch, new_paid_buys=delta, sales_verified_this_tick=None, reason=reason, financial_action_taken=False, provider_call_taken=False, production_transition_taken=False)
    rp = D/('SUPERVISOR_NO_DELTA_'+tag+'.json')
    with rp.open('x', encoding='utf-8') as f:
        json.dump(receipt, f, indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(), phase='OWNED_AUTHOR_ACTIVE' if active else 'FINANCIAL_UNKNOWN_HALT_NO_NEW_ADMISSIBLE_EVIDENCE', authors=active, reason=reason, financial_action_taken=False, production_transition_taken=False, coordination_owner=owner, coordination_lock_acquired=True)
    state['budget'].update(committed_wei=str(committed), remaining=remaining, unresolved=unresolved, confirmed_purchase_intents=confirmed, confirmed_batch_purchases=batch, new_paid_buys_this_tick=delta, sales_verified_this_tick=None)
    state['receipt_paths'].append(str(rp))
    tmp = sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        json.dump(state, f, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, sp)
    print(json.dumps(dict(receipt=str(rp), new_paid_buys=delta, confirmed_buys=confirmed+batch, unresolved=unresolved, remaining=remaining, active_authors=active, changed_artifacts=changed)))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner: lock.unlink()
