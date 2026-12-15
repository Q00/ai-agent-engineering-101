"""Read-only author custody check; no business/provider capabilities."""
import datetime, json, os, pathlib, sqlite3
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='active-author-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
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
    authors = []
    for p in psutil.process_iter():
        try:
            if p.name().lower() not in ('claude.exe', 'node.exe'): continue
            args = p.cmdline()
            if 'claude-opus-5-5' in args and pathlib.Path(p.cwd()).resolve() == R:
                authors.append(dict(pid=p.pid, birth=p.create_time(), ppid=p.ppid(), cwd=p.cwd(), model='claude-opus-5-5', result_path=str(D/'SALE_NATIVE_OPUS_20261201/completion_receipts/result.json')))
        except (psutil.AccessDenied, psutil.NoSuchProcess): pass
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
    reason = 'Verified live exact-Opus author in this project, with current sale-service completion launcher. Do not duplicate, interrupt, poll or apply candidate while author owns source. Financial UNKNOWN unchanged; no payment retry, activation or new provider call. Earlier 26-test checkpoint is offline evidence only.' if authors else 'Author no longer live at custody read; terminal receipt must be consumed before further admission. No financial transition permitted.'
    receipt = dict(observed_at=now.isoformat(), owner=owner, active_authors=authors, reason=reason, remaining=remaining, committed_wei=str(committed), unresolved=unresolved, new_paid_buys=delta, confirmed_buys=confirmed+batch, sales_verified_this_tick=None, financial_action_taken=False, provider_call_taken=False, production_transition_taken=False)
    rp = D/('SUPERVISOR_ACTIVE_AUTHOR_'+tag+'.json')
    with rp.open('x', encoding='utf-8') as f:
        json.dump(receipt, f, indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(), phase='OWNED_AUTHOR_ACTIVE' if authors else 'AUTHOR_EXIT_RECEIPT_CONSUMPTION_REQUIRED', authors=authors, reason=reason, next_action='After verified author exit consume exact completion_receipts EXIT/result and independently test saved candidate; retain financial UNKNOWN and maintenance until separate acceptance.', coordination_owner=owner, coordination_lock_acquired=True, financial_action_taken=False, production_transition_taken=False)
    state['budget'].update(committed_wei=str(committed), remaining=remaining, unresolved=unresolved, confirmed_purchase_intents=confirmed, confirmed_batch_purchases=batch, new_paid_buys_this_tick=delta, sales_verified_this_tick=None)
    state['receipt_paths'].append(str(rp))
    tmp = sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        json.dump(state, f, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, sp)
    print(json.dumps(receipt))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner: lock.unlink()
