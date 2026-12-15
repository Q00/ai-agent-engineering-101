"""Read-only supplier evidence delta; no payment, signing, or release."""
import datetime, hashlib, json, os, pathlib, sqlite3, urllib.request
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = dict(owner_id='supplier-delta-'+tag, pid=os.getpid(), birth=psutil.Process().create_time())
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
            if p.pid == os.getpid(): continue
            if p.name().lower() not in ('claude.exe','node.exe','python.exe','pythonw.exe'): continue
            if 'claude-opus-5-5' in p.cmdline() and str(R).lower() in p.cwd().lower():
                active.append(dict(pid=p.pid,birth=p.create_time(),ppid=p.ppid(),cwd=p.cwd(),model='claude-opus-5-5'))
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    sp = D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state = json.loads(sp.read_text(encoding='utf-8'))
    ep = D/'COST_PROOF/PARENT_INDEPENDENT_SUPPLIER_BINDING.json'
    raw = ep.read_bytes(); e = json.loads(raw)
    captured = pathlib.Path(e['private_raw_path']).read_bytes()
    assert hashlib.sha256(captured).hexdigest() == e['raw_sha256']
    matches = [x for x in json.loads(captured) if x.get('seq') == e['supplier_ledger_seq']]
    assert len(matches) == 1
    row = matches[0]; data = row['data']
    assert row['kind'] == 'supply' and row['round'] == 4
    assert data['units'] == [e['unit']] and data['sku'] == e['sku'] and data['tx_hash'] == e['tx_hash']
    assert data['total'] == e['supply_total_excluding_old_storage_credits']
    assert data['storage'] == e['storage_paid_in_that_transaction_credits']
    assert data['total'] + data['storage'] + data['fees'] == int(e['acquisition_payment_credits'])
    external = dict(verified=False)
    if not active:
        try:
            req = urllib.request.Request(e['supplier_origin']+'?after='+str(e['supplier_ledger_seq']-1), headers={'User-Agent':'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=12) as response:
                body = response.read(2000000)
            rows = json.loads(body)
            exact = [x for x in rows if x.get('seq') == e['supplier_ledger_seq']]
            external = dict(verified=exact == [row],sha256=hashlib.sha256(body).hexdigest(),rows=len(rows))
        except Exception as ex:
            external = dict(verified=False,error_type=type(ex).__name__)
    db = sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
    db.execute('BEGIN')
    committed = sum(int(x[0]) for x in db.execute('select total_wei from intents')) + sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
    confirmed = db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
    batch = db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
    unresolved = db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    db.rollback(); db.close()
    q,r = divmod(100*10**18-committed,10**18)
    remaining = str(q)+('.'+str(r).zfill(18).rstrip('0') if r else '')
    previous = state['budget']
    budget = dict(previous,committed_wei=str(committed),remaining=remaining,unresolved=unresolved,confirmed_purchase_intents=confirmed,confirmed_batch_purchases=batch,new_paid_buys_this_tick=confirmed+batch-previous['confirmed_purchase_intents']-previous['confirmed_batch_purchases'],sales_verified_this_tick=None)
    reason = 'Exact saved supplier row now binds old tissue unit/SKU/transaction and supply total; independently checked raw hash and row fields. Current-unit storage allocation and current grade-C demand remain unverified; sale_ready/publication remain false. Original separate purchase UNKNOWN remains unresolved; no release authorization. No new paid repair on unchanged failed boundaries.'
    receipt = dict(observed_at=now.isoformat(),owner=owner,active_authors=active,evidence_path=str(ep),evidence_sha256=hashlib.sha256(raw).hexdigest(),supplier_row_verified=True,external_readback=external,budget=budget,reason=reason,financial_action_taken=False,production_transition_taken=False,provider_call_taken=False,sale_ready=False,publication_allowed=False)
    rp = D/('SUPERVISOR_SUPPLIER_DELTA_'+tag+'.json')
    with rp.open('x',encoding='utf-8') as f: json.dump(receipt,f,indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(),phase='OWNED_AUTHOR_ACTIVE' if active else 'FINANCIAL_UNKNOWN_HALT_SUPPLIER_BINDING_CONSUMED',authors=active,budget=budget,reason=reason,next_action='Consume genuinely new current-unit storage/demand/native sale composition evidence, or exact original-payment reconciliation; retain UNKNOWN and maintenance. Do not repeat exhausted identical repair or resume buying.',financial_action_taken=False,production_transition_taken=False,coordination_lock_acquired=True,coordination_owner=owner)
    state['receipt_paths'].append(str(rp))
    tmp = sp.with_name(sp.name+'.'+tag+'.tmp')
    with tmp.open('x',encoding='utf-8') as f: json.dump(state,f,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,sp)
    print(json.dumps(dict(receipt=str(rp),external_readback=external,budget=budget,active_authors=active,sale_ready=False)))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner: lock.unlink()
