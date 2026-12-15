"""Finite foreground every-minute owner-buy consumer atop the verified PARENT_NEXT_WINDOW_RUN.py.

One invocation = at most one window attempt; no daemon, poll, sleep, wait-for-open or retry.
Official /api/restock closed => empty stdout, exit 0, nothing written, no model/quote/payment (even with no approval).
round != 4 => actionable stop before any other call.
Open window: global PID+birth lock (never stolen) -> latch -> parent-accepted ongoing approval pins -> >=30 s left (r37) ->
same original DB (init, unresolved=0, remaining > 100*CREDIT_WEI) -> O_EXCL window claim -> the ORIGINAL runner
(prepare -> official Market model decide -> sealed capture -> execute approval -> cmd_execute) in a bounded child.
Each window loads a fresh copy of the runner module with window-scoped WORK/OUT/CLAIM/CONTROL; ROOT, original DB,
snapshot, templates and owner amendment stay the runner's fixed paths. Root control/claim are never touched.
stdout: only an actual paid DB receipt or an actionable BLOCKED line. Any uncertain outcome sets a global latch that
only the parent may clear after reconciliation.

usage: continuous_owner_buy.py --run | --check | --print-template | --help
"""
from pathlib import Path
import sys, os, io, re, json, time, hashlib, sqlite3, subprocess, contextlib, importlib.util, urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
for _p in (KIT, HERE.parent / 'SCOPE_EXPANSION_1575830041672032368', HERE.parent, ROOT, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import decision_transport_launch as transport  # noqa: E402
import owner_batch as ob  # noqa: E402

RUNNER = HERE / 'PARENT_NEXT_WINDOW_RUN.py'
SDK_MARKET_KIT = KIT / 'market_kit.py'
APPROVAL = HERE / 'CONTINUOUS_BUY_APPROVAL.json'      # written only by the parent; never by this module
STATE = HERE / 'CONTINUOUS_BUY_STATE'
PYTHON = ROOT / '.venv' / 'Scripts' / 'python.exe'
LAUNCH_ARGV = [str(PYTHON), '-I', 'CONTINUOUS_BUY_LAUNCH.py']   # isolated: ignores PYTHON* env, user site
SCHEDULE = '* * * * *'
ONGOING_MESSAGE_ID = '1576978634256818258'
MARKET = 'https://market.ourolabs.ai'
ROUND = 4
MIN_OPEN_S = 30                       # r37 owner chat "30초로 낮춰" (was 90)
# ROLLING_SALE r12: the owner's explicit cap raise (exact record; any other budget_increase value is refused).
BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"; 2026-12-03 "예산 300으로 올려줘"; '
                                 '2026-12-06 "500까지 하자"; 2026-12-06 "예산 1000까지 올려"; 2026-12-08 "한도 올려" -> "2,000 tOKRW"',
                   'from_wei': str(ob.CAP_WEI),
                   'to_wei': str(ob.LIFETIME_WEI)}
GAS_RESERVE_CREDITS = 1200    # AUTOBUY_RESUME_20261202: == runner GAS_RESERVE_CREDITS (real gas ~1021 credits)
CHILD_TIMEOUT_S = 450          # validated runner: model 170 s + native 240 s + 40 s prepare/readback
MAX_RUNTIME_S = 540            # launcher 480s + <=30s owned-tree cleanup + startup margin
CLEAN_NO_QUOTE = {'deferred_closed_window_no_quote', 'deferred_insufficient_window_time_no_quote',
                  'no_valid_market_decision_no_quote', 'model_quantity_invalid_no_quote',
                  'window_ended_before_execution_no_quote', 'deferred_supply_closed_429_no_retry'}
NO_MONEY_BLOCKED = {'pin_mismatch_reapproval_required_no_quote', 'prepare_failed_no_quote',
                    'snapshot_source_pin_mismatch_no_quote', 'approval_invalid_no_quote',
                    'remaining_budget_exhausted_no_quote', 'child_approval_invalid_no_quote'}
configure_runner = None        # offline tests only: attach fakes to the fresh in-process runner copy


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def path(name):
    return STATE / name


def http_json(url, timeout=20):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def emit(x):
    print(json.dumps(x, ensure_ascii=False, default=str), flush=True)


def blocked(reason, **kw):
    emit({'state': 'BLOCKED', 'reason': reason, **kw})
    return 2


def restock():
    w = http_json(MARKET + '/api/restock')
    if not (isinstance(w, dict) and type(w.get('open')) is bool
            and all(type(w.get(k)) in (int, float) for k in ('now', 'closes_at'))):
        raise RuntimeError(f'restock_shape:{str(w)[:200]}')
    return w


def load_runner(name='continuous_runner_probe'):
    """Fresh module object from the unmodified runner file: its operational globals are a private copy."""
    spec = importlib.util.spec_from_file_location(name, RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- parent-accepted ongoing approval ---------------------------------------------------------------------------
def pins(R):
    return {'owner_message_id': ONGOING_MESSAGE_ID, 'previous_owner_message_id': R.OWNER_ID,
            'continuous_script_sha256': sha(__file__),
            'launcher_script_sha256': sha(HERE / 'CONTINUOUS_BUY_LAUNCH.py'), 'runner_script': str(RUNNER),
            'runner_script_sha256': sha(RUNNER), 'source_manifest_sha256': transport.source_manifest_sha(),
            'sdk_market_kit': str(SDK_MARKET_KIT), 'sdk_market_kit_sha256': sha(SDK_MARKET_KIT),
            'db_path': str(transport.DB_PATH), 'init_id': R.INIT_ID, 'lifetime_cap_wei': str(ob.LIFETIME_WEI),
            'gas_reserve_credits': GAS_RESERVE_CREDITS, 'state_dir': str(STATE), 'schedule': SCHEDULE}


def approval_problems(R):
    if not APPROVAL.exists():
        return ['continuous_approval_missing']
    try:
        a = json.loads(APPROVAL.read_bytes())
    except ValueError:
        return ['continuous_approval_unparseable']
    p = [] if a.get('accepted') is True else ['continuous_approval_not_accepted']
    if a.get('budget_increase') != BUDGET_INCREASE:
        p.append('budget_increase_not_owner_record')
    return p + [f'{k}_mismatch' for k, v in pins(R).items() if a.get(k) != v]


def template(R):
    return {'accepted': False, 'budget_increase': dict(BUDGET_INCREASE), **pins(R),
            'approval_path': str(APPROVAL),
            'delegation': ('Parent-only acceptance. Each open window gets a per-window PARENT_NEXT_WINDOW_CONTROL.json '
                           'under state_dir/windows/<id>/ carrying the runner-validated previous owner_message_id, '
                           'current source manifest and original runner script hash. Root control/claim untouched.'),
            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 -> 500 -> 1000 -> 2000 tOKRW (same DB, install_cap + '
                   'install_cap2 + install_cap3 + install_cap4 + install_cap5 trigger swaps); no other increase.',
            'launcher': {'argv': LAUNCH_ARGV, 'workdir': str(HERE), 'schedule': SCHEDULE, 'no_agent': True,
                         'max_runtime_s': MAX_RUNTIME_S}}


# --- global lock / latch ----------------------------------------------------------------------------------------
def birth(pid):
    """Creation FILETIME of a RUNNING process, else None (kernel32; no third-party dependency)."""
    import ctypes
    from ctypes import wintypes
    if type(pid) is not int or pid <= 0:
        return None
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        code = wintypes.DWORD()
        if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:   # STILL_ACTIVE
            return None
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
            return None
        return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime
    finally:
        k.CloseHandle(h)


def acquire_lock():
    """('acquired'|'overlap'|'dead_or_unreadable', holder). A dead holder is NEVER auto-stolen."""
    STATE.mkdir(parents=True, exist_ok=True)
    me = {'pid': os.getpid(), 'birth': birth(os.getpid()), 'created': time.time(), 'argv': sys.argv[1:]}
    try:
        fd = os.open(str(path('GLOBAL.lock')), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        try:
            h = json.loads(path('GLOBAL.lock').read_bytes())
        except ValueError:
            return 'dead_or_unreadable', None
        live = type(h.get('pid')) is int and h.get('birth') is not None and birth(h['pid']) == h['birth']
        return ('overlap' if live else 'dead_or_unreadable'), h
    with os.fdopen(fd, 'w') as f:
        json.dump(me, f)
    return 'acquired', me


def release_lock(me):
    try:
        if json.loads(path('GLOBAL.lock').read_bytes()) == me:
            path('GLOBAL.lock').unlink()
    except (OSError, ValueError):
        pass


def set_latch(reason, **kw):
    try:
        fd = os.open(str(path('LATCH.json')), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        return
    with os.fdopen(fd, 'w') as f:
        json.dump({'reason': reason, 'created': time.time(), **kw}, f, default=str)


# --- original DB readback (read-only) ---------------------------------------------------------------------------
def readback(R):
    con = sqlite3.connect(Path(transport.DB_PATH).as_uri() + '?mode=ro', uri=True)
    try:
        if con.execute('select init_id from authority').fetchall() != [(R.INIT_ID,)]:
            raise RuntimeError('authority_init_mismatch')
        names = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        led = ob.ledger_status(con)
        paid = con.execute("select count(*) from batch_units u where exists(select 1 from batch_outcomes o "
                           "where o.intent_id = u.id and o.status = 'confirmed')").fetchone()[0] \
            if {'batch_units', 'batch_outcomes'} <= names else 0
        rec = con.execute('select unit_id, sku, quote_id, tx_hash, state, ready from batch_hold_receipts '
                          'order by unit_id').fetchall() if 'batch_hold_receipts' in names else []
    finally:
        con.close()
    return {'ledger': led, 'paid_batch_units': paid, 'hold_receipts': [list(r) for r in rec]}


def counts(rb, rows=None):
    rows = rb['hold_receipts'] if rows is None else rows
    return {'paid_units': rb['paid_batch_units'], 'hold_receipts': len(rows),
            'ready_false': sum(1 for r in rows if r[5] == 0)}


# --- window execution through the original runner ---------------------------------------------------------------
def window_dir(wid):
    if not re.fullmatch(r'r4_\d+', wid):
        raise ValueError('window_id')
    return path('windows') / wid


def child_owner_problems(wid):
    """A child has no independent authority: require its live PID+birth parent and exact approval-bound claim."""
    try:
        holder = json.loads(path('GLOBAL.lock').read_bytes())
        claim = json.loads((window_dir(wid) / 'WINDOW_CLAIM.json').read_bytes())
        if holder.get('birth') is None or birth(holder['pid']) != holder['birth']:
            return ['child_parent_not_live']
        if any(claim.get(k) != holder.get(k) for k in ('pid', 'birth')):
            return ['child_claim_owner_mismatch']
        if claim.get('approval_sha256') != sha(APPROVAL):
            return ['child_claim_approval_mismatch']
        w = claim['window']
        if w.get('round') != ROUND or f"r4_{int(w['closes_at'])}" != wid:
            return ['child_claim_window_mismatch']
        if path('LATCH.json').exists():
            return ['global_latch_parent_reconcile_required']
        return []
    except (OSError, ValueError, KeyError, TypeError):
        return ['child_ownership_evidence_missing_or_invalid']


def run_window(wid):
    """In-process: fresh runner copy, window-scoped WORK/OUT/CLAIM/CONTROL, runner stdout kept out of our stdout."""
    wdir = window_dir(wid)
    R = load_runner(f'continuous_runner_{wid}')
    R.WORK, R.OUT = wdir, wdir / 'MAIN_NEXT_WINDOW_RESULT.json'
    R.CLAIM, R.CONTROL = wdir / 'PARENT_NEXT_WINDOW_CLAIM.json', wdir / 'PARENT_NEXT_WINDOW_CONTROL.json'
    if configure_runner:
        configure_runner(R)
    original_window, original_pins = R.window_state, R.pin_problems

    def bound_window():
        w = original_window()
        claimed_close = int(wid.split('_', 1)[1])
        if (w.get('round') == ROUND and f"r4_{int(w['closes_at'])}" != wid
                and isinstance(w.get('now'), (int, float)) and w['now'] >= claimed_close):
            return dict(w, open=False, closes_at=claimed_close)   # r39: claimed window ended -> clean no-quote
        if w.get('round') != ROUND or f"r4_{int(w['closes_at'])}" != wid:
            raise RuntimeError('claimed_window_or_round_changed_no_retry')
        return w

    def bound_pins(control):
        return original_pins(control) + approval_problems(R) + child_owner_problems(wid)

    R.window_state, R.pin_problems = bound_window, bound_pins
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            p = approval_problems(R) + child_owner_problems(wid)
            if p:
                R.save({'state': 'child_approval_invalid_no_quote', 'problems': p})
            else:
                R.run(True)
    except Exception as e:   # mirror the runner's own __main__ handler: record, never retry
        R.OUT.write_text(json.dumps({'state': 'halted_no_automatic_retry', 'error_class': type(e).__name__,
                                     'error': str(e)[:500]}), encoding='utf-8')
    finally:
        (wdir / 'runner_stdout.txt').write_text(buf.getvalue(), encoding='utf-8')
    return json.loads(R.OUT.read_bytes()) if R.OUT.exists() else {'state': 'runner_no_output'}


def kill_tree(proc):
    subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    proc.wait(timeout=10)


def child_runner(wid, argv=None, timeout=CHILD_TIMEOUT_S):
    """Bounded child process; on timeout the whole process tree is killed and the outcome is UNCERTAIN."""
    wdir = window_dir(wid)
    argv = argv or [sys.executable, '-I', str(Path(__file__).resolve()), '--window-child', wid]
    with open(wdir / 'child_stdout.txt', 'wb') as so, open(wdir / 'child_stderr.txt', 'wb') as se:
        p = subprocess.Popen(argv, cwd=str(HERE), stdin=subprocess.DEVNULL, stdout=so, stderr=se)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(p)
            return {'state': 'execution_timeout_uncertain', 'child_pid': p.pid, 'timeout_s': timeout}
    out = wdir / 'MAIN_NEXT_WINDOW_RESULT.json'
    return json.loads(out.read_bytes()) if out.exists() else {'state': 'child_exit_without_result', 'rc': rc}


def classify(out, before, after):
    """('silent'|'blocked'|'paid'|'latch', reason). Failures are never clean."""
    new_paid = after['paid_batch_units'] - before['paid_batch_units']
    new_rows = [r for r in after['hold_receipts'] if r not in before['hold_receipts']]
    st, ex = out.get('state'), out.get('execution') or {}
    if after['ledger']['unresolved'] != 0:
        return 'latch', 'UNKNOWN_after_window'
    if new_paid == 0 and not new_rows and st in CLEAN_NO_QUOTE:
        return 'silent', st
    if new_paid == 0 and not new_rows and st in NO_MONEY_BLOCKED:
        return 'blocked', st
    # AUTOBUY_RESUME_20261202: a halt BEFORE any admission (e.g. gas preflight) left committed spend unchanged and
    # nothing unresolved: no unit, no signature, no payment. Report it as blocked instead of a reconcile latch.
    if (new_paid == 0 and not new_rows and after['ledger']['committed_wei'] == before['ledger']['committed_wei']
            and st == 'execution_returned_verify_receipts' and (out.get('execution') or {}).get('ok') is False):
        return 'blocked', f'no_admission:{st}'
    if st == 'execution_returned_verify_receipts' and ex.get('ok') is True and new_paid > 0 \
            and len(new_rows) == new_paid:
        return 'paid', st
    return 'latch', f'uncertain_outcome:{st}'


def locked_tick(w, runner):
    if path('LATCH.json').exists():
        return blocked('global_latch_parent_reconcile_required', latch=json.loads(path('LATCH.json').read_bytes()))
    R = load_runner()
    p = approval_problems(R)
    if p:
        return blocked('continuous_approval_invalid', problems=p, approval=str(APPROVAL))
    if w['closes_at'] - w['now'] < MIN_OPEN_S:
        return 0
    before = readback(R)
    if before['ledger']['unresolved'] != 0:
        set_latch('UNKNOWN_before_window', ledger=before['ledger'])
        return blocked('UNKNOWN_allstop_parent_reconcile', ledger=before['ledger'])
    if int(before['ledger']['remaining_wei']) <= GAS_RESERVE_CREDITS * ob.CREDIT_WEI:
        return blocked('lifetime100_budget_exhausted_stop', ledger=before['ledger'])
    wid = f"r{ROUND}_{int(w['closes_at'])}"
    wdir = window_dir(wid)
    wdir.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(wdir / 'WINDOW_CLAIM.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        return 0                                   # at most one decision/execution per window, even failures
    with os.fdopen(fd, 'w') as f:
        json.dump({'pid': os.getpid(), 'birth': birth(os.getpid()), 'created': time.time(), 'window': w,
                   'approval_sha256': sha(APPROVAL), 'before': before}, f, default=str)
    (wdir / 'PARENT_NEXT_WINDOW_CONTROL.json').write_text(json.dumps({
        'accepted': True, 'owner_message_id': R.OWNER_ID, 'source_manifest_sha256': transport.source_manifest_sha(),
        'script_sha256': sha(RUNNER), 'delegated_by': {'continuous_approval_sha256': sha(APPROVAL),
                                                        'ongoing_message_id': ONGOING_MESSAGE_ID, 'window_id': wid}},
        indent=2), encoding='utf-8')
    try:
        out = runner(wid)
        after = readback(R)
        kind, reason = classify(out, before, after)
    except Exception as e:
        out, after, kind, reason = {'state': 'wrapper_error'}, None, 'latch', f'wrapper_error:{type(e).__name__}'
    rec = {'window_id': wid, 'kind': kind, 'reason': reason, 'runner_state': out.get('state')}
    if after is not None:
        new_rows = [r for r in after['hold_receipts'] if r not in before['hold_receipts']]
        rec.update(total=counts(after), new=dict(counts(after, new_rows),
                                                 paid_units=after['paid_batch_units'] - before['paid_batch_units']),
                   new_receipts=new_rows, remaining_wei=after['ledger']['remaining_wei'])
    if isinstance(out.get('market_decision'), dict):
        d = out['market_decision']
        rec['market_decision'] = {k: d.get(k) for k in ('sku', 'proposed_purchase_qty', 'expected_resale_credits')}
    (wdir / 'WINDOW_RESULT.json').write_text(json.dumps({**rec, 'runner_out': out}, indent=2, default=str),
                                             encoding='utf-8')
    if kind == 'latch':
        set_latch(reason, window_id=wid)
        emit({'state': 'BLOCKED', 'latched': True, **rec})
        return 2
    if kind == 'blocked':
        emit({'state': 'BLOCKED', **rec})
        return 2
    if kind == 'paid':
        emit({'state': 'PAID_HOLD_RECEIPT', **rec})
    return 0


def tick(runner=None):
    """One foreground invocation; returns the exit code."""
    w = restock()
    if w.get('round') != ROUND:
        return blocked('out_of_round_stop', window=w)
    if not w['open']:
        return 0                                   # official closed: silent, nothing written
    state, holder = acquire_lock()
    if state == 'overlap':
        return 0
    if state != 'acquired':
        return blocked('global_lock_dead_or_unreadable_holder_manual_reconcile', holder=holder,
                       lock=str(path('GLOBAL.lock')))
    try:
        return locked_tick(w, runner or child_runner)
    finally:
        release_lock(holder)


def main(argv):
    if argv in (['-h'], ['--help']):
        print(__doc__)
        return 0
    if argv == ['--print-template']:
        print(json.dumps(template(load_runner()), indent=2))
        return 0
    if argv == ['--check']:
        R = load_runner()
        print(json.dumps({'check_only': True, 'approval_problems': approval_problems(R), 'pins': pins(R),
                          'latch': path('LATCH.json').exists(), 'lock': path('GLOBAL.lock').exists()}, indent=2))
        return 0
    if len(argv) == 2 and argv[0] == '--window-child':
        wdir = window_dir(argv[1])
        if not (wdir / 'WINDOW_CLAIM.json').exists():
            raise RuntimeError('unclaimed_window')
        run_window(argv[1])
        return 0
    if argv == ['--run']:
        try:
            return tick()
        except Exception as e:
            return blocked('wrapper_error_no_retry', error_class=type(e).__name__)
    print(__doc__, file=sys.stderr)
    return 64


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
