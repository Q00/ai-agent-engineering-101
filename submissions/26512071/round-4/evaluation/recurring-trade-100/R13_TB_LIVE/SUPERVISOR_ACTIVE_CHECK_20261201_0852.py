"""One read-only active-author tick; no business execution or author duplication."""
import datetime, json, os, sqlite3
from decimal import Decimal
from pathlib import Path
import psutil

D = Path(__file__).resolve().parent
R = D.parents[2]
now = datetime.datetime.now(datetime.timezone.utc)
tag = now.strftime('%Y%m%dT%H%M%S%fZ')
owner = {'owner_id': 'active-author-check-' + tag, 'pid': os.getpid(), 'birth': psutil.Process().create_time()}
lock = D / 'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try:
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION')
    raise SystemExit(0)
with os.fdopen(fd, 'w', encoding='utf-8') as f:
    json.dump(owner, f); f.flush(); os.fsync(f.fileno())
try:
    sp = D / 'CONTINUOUS_SUPERVISOR_STATE.json'
    state = json.loads(sp.read_text(encoding='utf-8'))
    active = []
    for p in psutil.process_iter():
        try:
            if p.name().lower() != 'claude.exe' or Path(p.cwd()).resolve() != R:
                continue
            args = p.cmdline()
            if '--model' not in args or args[args.index('--model') + 1] != 'claude-opus-5-5':
                continue
            active.append({'pid': p.pid, 'birth': p.create_time(), 'parent_pid': p.ppid(), 'cwd': p.cwd(), 'model_requested': 'claude-opus-5-5'})
        except (psutil.Error, OSError, ValueError):
            pass
    if not active:
        raise RuntimeError('Author exited before status persistence; requires receipt consumption, not active label')
    receipt_dir = D / 'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition'
    for a in active:
        a.update(launch_receipt=str(receipt_dir / 'launch.json'), result_directory=str(receipt_dir), result_path_verified=False)
    db_path = R / '.kit/recurring_trade_100_v1.sqlite3'
    db = sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)
    try:
        db.execute('BEGIN')
        committed = sum(int(x[0]) for x in db.execute('select total_wei from intents')) + sum(int(x[0]) for x in db.execute('select total_wei from batch_units'))
        confirmed = db.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
        batch = db.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
        unresolved = db.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
        db.rollback()
    finally:
        db.close()
    delta = confirmed + batch - state['budget']['confirmed_purchase_intents'] - state['budget']['confirmed_batch_purchases']
    remaining = format(Decimal(100) - Decimal(committed) / Decimal(10**18), 'f')
    reason = 'Exact Opus native author is alive in the student root; no duplicate author, tests, deployment or financial executor admitted. Buy halt persists with unresolved liability. Existing price-provenance revision lacks specific authorization; silence is not approval.'
    receipt = {'schema': 'continuous-supervisor-readonly/v1', 'observed_at': now.isoformat(), 'owner': owner, 'active_authors': active, 'phase': 'BOOT_COMPOSITION_AUTHOR_ACTIVE_FINANCIAL_HALT', 'reason': reason, 'ledger_path': str(db_path), 'committed_wei': str(committed), 'remaining_wei': str(100 * 10**18 - committed), 'remaining': remaining, 'unresolved': unresolved, 'confirmed_purchase_intents': confirmed, 'confirmed_batch_purchases': batch, 'new_paid_buys_this_tick': delta, 'sales_verified_this_tick': None, 'financial_action_taken': False, 'production_transition_taken': False, 'provider_call_taken': False}
    rp = D / ('SUPERVISOR_ACTIVE_AUTHOR_' + tag + '.json')
    with rp.open('x', encoding='utf-8') as f:
        json.dump(receipt, f, indent=2); f.flush(); os.fsync(f.fileno())
    state.update(observed_at=now.isoformat(), phase=receipt['phase'], authors=active, reason=reason, next_action='On verified author exit consume exact boot_composition terminal receipt and independently verify source-only acceptance; preserve UNKNOWN halt and pending formal price-revision authorization.', financial_action_taken=False, production_transition_taken=False, coordination_lock_acquired=True, coordination_owner=owner)
    state['budget'].update({k: receipt[k] for k in ('committed_wei', 'remaining_wei', 'remaining', 'unresolved', 'confirmed_purchase_intents', 'confirmed_batch_purchases', 'new_paid_buys_this_tick', 'sales_verified_this_tick')})
    state['receipt_paths'].append(str(rp))
    tmp = sp.with_name(sp.name + '.' + tag + '.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        json.dump(state, f, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, sp)
    print(json.dumps({'receipt': str(rp), 'phase': receipt['phase'], 'active_authors': active, 'remaining': remaining, 'unresolved': unresolved, 'new_paid_buys': delta, 'confirmed_purchase_intents': confirmed, 'confirmed_batch_purchases': batch}))
finally:
    if json.loads(lock.read_text(encoding='utf-8')) == owner:
        lock.unlink()
