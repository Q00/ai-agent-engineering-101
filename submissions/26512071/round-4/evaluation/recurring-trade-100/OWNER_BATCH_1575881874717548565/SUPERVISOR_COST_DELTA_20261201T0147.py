"""Read-only evidence consumption; never enables financial execution."""
import datetime, hashlib, json, os, pathlib, sqlite3
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='cost-delta-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
lock = D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
try:
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(owner, f); f.flush(); os.fsync(f.fileno())
    active = []
    for p in psutil.process_iter():
        try:
            if p.pid == os.getpid() or p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'): continue
            args, cwd = p.cmdline(), p.cwd()
            if 'claude-opus-5-5' in args and str(R).lower() in cwd.lower():
                active.append(dict(pid=p.pid,birth=p.create_time(),ppid=p.ppid(),cwd=cwd,model='claude-opus-5-5'))
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    sp = D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state = json.loads(sp.read_text(encoding='utf-8'))
    ep = D/'COST_PROOF/PARENT_FRESH_CHAIN_CERT_VERIFICATION.json'
    raw = ep.read_bytes(); evidence = json.loads(raw)
    assert evidence['sale_ready'] is False and evidence['publication_allowed'] is False
    assert evidence['storage_included'] is False
    assert evidence['supplier_invoice_or_cryptographic_tx_to_unit_binding_verified'] is False
    db = sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro', uri=True)
    db.execute('BEGIN')
    committed = sum(int(x[0]) for x in db.execute('select total_wei from intents')) + sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
    confirmed = db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batch = db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unresolved = db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    db.rollback(); db.close()
    q,r = divmod(100*10**18-committed,10**18)
    remaining = str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
    previous = state['budget']
    budget = dict(previous, committed_wei=str(committed), remaining=remaining, unresolved=unresolved, confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=confirmed+batch-previous['confirmed_purchase_intents']-previous['confirmed_batch_purchases'],sales_verified_this_tick=None)
    reason = 'New saved parent chain/certificate evidence consumed. It explicitly lacks authenticated transaction-to-unit cost binding and storage; cannot authorize sale release. Original payment UNKNOWN remains unresolved and conditional release authorization remains ungranted. No new failing source/counterexample warrants repeating exhausted paid repair. Existing-stock sale composition still NOT_READY.'
    result = dict(observed_at=now.isoformat(), owner=owner, active_authors=active, evidence_path=str(ep), evidence_sha256=hashlib.sha256(raw).hexdigest(), evidence=evidence, budget=budget, reason=reason,financial_action_taken=False,production_transition_taken=False,provider_call_taken=False,sales_coverage='not refreshed; no zero-sale assertion')
    rp = D/('SUPERVISOR_COST_DELTA_'+tag+'.json')
    with rp.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2);f.flush();os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(),phase='OWNED_AUTHOR_ACTIVE' if active else 'FINANCIAL_UNKNOWN_HALT_PARTIAL_COST_EVIDENCE_CONSUMED',authors=active,budget=budget,reason=reason,next_action='Consume only genuinely new exact original-payment reconciliation or authenticated supplier quote/payment/unit cost evidence; retain UNKNOWN and maintenance. No retry, reserve release, buy schedule resumption or identical paid author relaunch.',financial_action_taken=False,production_transition_taken=False,coordination_lock_acquired=True,coordination_owner=owner)
    state['receipt_paths'].append(str(rp))
    tmp=sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f:json.dump(state,f,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,sp)
    print(json.dumps(dict(receipt=str(rp),phase=state['phase'],budget=budget,active_authors=active,financial_action_taken=False)))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner: lock.unlink()
