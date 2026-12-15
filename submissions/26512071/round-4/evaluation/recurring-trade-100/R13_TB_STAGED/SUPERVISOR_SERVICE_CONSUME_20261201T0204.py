"""Consume new offline service receipt without financial capability."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='service-consume-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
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
    active = []
    for p in psutil.process_iter():
        try:
            if p.pid == os.getpid() or p.name().lower() not in ('claude.exe','node.exe'): continue
            args = p.cmdline()
            if any('claude-opus-5-5' in a for a in args) and str(R).lower() in p.cwd().lower():
                active.append(dict(pid=p.pid, birth=p.create_time(), ppid=p.ppid(), cwd=p.cwd(), model='claude-opus-5-5'))
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    paths = [D/'SALE_NATIVE_OPUS_20261201/SERVICE_IMPLEMENT_RESULT.json', D/'SALE_NATIVE_OPUS_20261201/SERVICE_PARENT_VERIFICATION.json', D/'SUPERVISOR_SERVICE_ACCEPTANCE_20261130T170636913288Z.json']
    artifacts = [dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths]
    result = json.loads(paths[0].read_text(encoding='utf-8'))
    test = json.loads(paths[2].read_text(encoding='utf-8'))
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
    reason = 'Consumed new SERVICE_IMPLEMENT_RESULT and independently reran isolated real-wire service tests (5 PASS). Not production-ready: start does not launch listener, fresh official price provider absent, parent activation provenance and post-sign inventory/storage validation incomplete, cross-process issuance exclusion unproven. Author ended without final receipt after 420s; no duplicate paid retry of unchanged failure. Financial UNKNOWN and missing specific reconciliation authorization persist.'
    receipt = dict(observed_at=now.isoformat(),owner=owner,active_authors=active,artifacts=artifacts,offline_test_exit=test['exit_code'],service_overall=result['overall'],operational_missing=result['operational_missing'],committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys=delta,sales_verified_this_tick=None,reason=reason,financial_action_taken=False,provider_call_taken=False,production_transition_taken=False)
    rp = D/('SUPERVISOR_SERVICE_CONSUME_'+tag+'.json')
    with rp.open('x', encoding='utf-8') as f:
        json.dump(receipt,f,indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(),phase='SERVICE_OFFLINE_CONSUMED_PRODUCTION_BLOCKED_FINANCIAL_UNKNOWN',authors=active,reason=reason,financial_action_taken=False,production_transition_taken=False,coordination_owner=owner,coordination_lock_acquired=True,next_action='Do not resume finance or activate partial service. Await genuinely new source/evidence or parent-authorized corrected production provider, storage proof and activation boundary; retain prior UNKNOWN and maintenance. No repeated identical paid repair.')
    state['latest_readonly_verification'] = dict(observed_at=now.isoformat(),receipt=str(paths[2]),result='OFFLINE_SERVICE_PASS_NOT_PRODUCTION_ACCEPTANCE',model_attribution='Existing source author claude-opus-5-5; this execution deterministic parent verification',executions=5)
    state['budget'].update(committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=delta,sales_verified_this_tick=None)
    state['receipt_paths'].extend([str(p) for p in paths]+[str(rp)])
    tmp = sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f:
        json.dump(state,f,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,sp)
    print(json.dumps(dict(receipt=str(rp),phase=state['phase'],active_authors=active,new_paid_buys=delta,confirmed_buys=confirmed+batch,unresolved=unresolved,remaining=remaining,offline_test_exit=test['exit_code'])))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner:
        lock.unlink()
