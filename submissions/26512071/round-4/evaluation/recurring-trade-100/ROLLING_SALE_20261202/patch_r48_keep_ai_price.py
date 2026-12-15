"""ROLLING_SALE round 48 (owner chat 2026-12-09 "왜그러냐 이거 맨날 고치라고 했는데": listed prices ~2x the market).
Root cause: renew re-asks the Market AI every 3 h (RESELECT_AFTER_S); when that call fails (26/54 cached outcomes were
model_error) the cache entry is overwritten (nonce lost) and HOLD_RETRY_S (3 h) blocks a retry, so held units fall back
to the purchase-time resale guess (round numbers, ~2x market) although the previous Market AI selection is still valid
for 12 h (SELECTION_MAX_AGE; the sale service accepts 24 h). Also the 300 s Hermes subprocess timeout killed long renews
before the cache was written, and left RENEW.lock behind (renew stalls).
 renew.py   selections(): a still-loadable previous selection (same units, < SELECTION_MAX_AGE) keeps the price when a
            re-ask fails or is held back; model_error retried after MODEL_ERROR_RETRY_S (15 min) not 3 h; last good nonce
            kept as last_nonce; cache written after every SKU. Lock: a live holder (Windows process check) is never
            stolen (up to LOCK_MAX_S 40 min); a dead holder's lock is archived, not deleted.
 scripts/round4_rolling_sale_renew_tick.py   starts renew detached (no 300 s kill); renew's own lock prevents overlap.
Prices are still only Market AI outputs (sealed selections or the purchase decision); floors/verification unchanged."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
T = Path('C:/Users/qkrgk/AppData/Local/hermes/scripts/round4_rolling_sale_renew_tick.py')
HERE = Path(__file__).resolve().parent
STG = HERE / 'staged_r48'
STG.mkdir(exist_ok=True)
for src in (W / 'renew.py', T):
    shutil.copyfile(src, STG / src.name)

patch(STG / 'renew.py', [
("""HOLD_RETRY_S = 3 * 3600
""", """HOLD_RETRY_S = 3 * 3600
MODEL_ERROR_RETRY_S = 15 * 60        # r48 owner "맨날 고치라고 했는데": transient model desk errors retried soon
LOCK_MAX_S = 40 * 60                 # r48: a live renew (detached, may take 10-20 min) is never stolen below this age


def _pid_alive(pid):
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259                  # STILL_ACTIVE
    except (OSError, ValueError, AttributeError):
        return False
"""),
("""    sels, skipped = {}, {}
    for sku, units in sorted(by.items()):
        c = cache.get(sku) or {}
        sel = None
        if c.get('nonce'):
            try:
                s, ssha = rs.load_selection(c['nonce'], now=now)
                if sorted(x['unit'] for x in s['facts']['units']) == sorted(units) and now - s['issued_at'] < RESELECT_AFTER_S:
                    sel = (s, ssha)
            except (OSError, ValueError):
                sel = None
        if sel is None and c.get('outcome') not in (None, 'selected') and now - c.get('at', 0) < HOLD_RETRY_S                 and sorted(c.get('units') or []) == sorted(units):
            for un in units:
                skipped[un] = 'stock_selection_' + c['outcome']
            continue
        if sel is None and allow_rpc:
            import batch_cli
            code, r = batch_cli._rpc('POST', 'stock-select', {'sku': sku}, timeout=240)
            if code in (200, 422) or r.get('error') in ('facts_unavailable', 'model_error'):   # never cache transport errors
                cache[sku] = {'nonce': r.get('nonce'), 'outcome': r.get('outcome') or r.get('error') or str(code), 'at': now,
                              'units': units, 'price': r.get('price')}
            if code == 200 and r.get('outcome') == 'selected':
                sel = rs.load_selection(r['nonce'], now=time.time())   # issued inside the actor after our tick began
        if sel is None:
            for un in units:
                skipped.setdefault(un, 'stock_selection_' + str((cache.get(sku) or {}).get('outcome')))
            continue
        sels[sku] = sel
    SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    return sels, skipped
""", """    sels, skipped = {}, {}
    for sku, units in sorted(by.items()):
        c = cache.get(sku) or {}
        sel = prev = None
        for key in ('nonce', 'last_nonce'):                  # r48: previous Market AI price stays while still valid
            if sel is not None or not c.get(key):
                continue
            try:
                s, ssha = rs.load_selection(c[key], now=now)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if sorted(x['unit'] for x in s['facts']['units']) != sorted(units):
                continue
            if key == 'nonce' and now - s['issued_at'] < RESELECT_AFTER_S:
                sel = (s, ssha)
            elif prev is None:
                prev = (s, ssha)
        retry_s = MODEL_ERROR_RETRY_S if c.get('outcome') == 'model_error' else HOLD_RETRY_S
        if sel is None and c.get('outcome') not in (None, 'selected') and now - c.get('at', 0) < retry_s \\
                and sorted(c.get('units') or []) == sorted(units):
            if prev is not None:
                sels[sku] = prev
            else:
                for un in units:
                    skipped[un] = 'stock_selection_' + c['outcome']
            continue
        if sel is None and allow_rpc:
            import batch_cli
            code, r = batch_cli._rpc('POST', 'stock-select', {'sku': sku}, timeout=240)
            if code in (200, 422) or r.get('error') in ('facts_unavailable', 'model_error'):   # never cache transport errors
                last = c.get('nonce') if c.get('outcome') == 'selected' else c.get('last_nonce')
                cache[sku] = {'nonce': r.get('nonce'), 'outcome': r.get('outcome') or r.get('error') or str(code), 'at': now,
                              'units': units, 'price': r.get('price'), 'last_nonce': last}
                SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')   # r48: per SKU
            if code == 200 and r.get('outcome') == 'selected':
                sel = rs.load_selection(r['nonce'], now=time.time())   # issued inside the actor after our tick began
        if sel is None and prev is not None:
            sel = prev
        if sel is None:
            for un in units:
                skipped.setdefault(un, 'stock_selection_' + str((cache.get(sku) or {}).get('outcome')))
            continue
        sels[sku] = sel
    SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    return sels, skipped
"""),
("""        except FileExistsError:
            if time.time() - LOCK.stat().st_mtime < 900:
                log({'renew': 'skip', 'why': 'renew_lock'}); return 0
            LOCK.unlink(); return 0
""", """        except FileExistsError:
            try:
                holder = int(LOCK.read_text().strip() or 0)
            except (OSError, ValueError):
                holder = 0
            age = time.time() - LOCK.stat().st_mtime
            if (_pid_alive(holder) and age < LOCK_MAX_S) or (not holder and age < 900):
                log({'renew': 'skip', 'why': 'renew_lock', 'holder': holder, 'age_s': round(age)}); return 0
            LOCK.rename(WIN / ('RENEW.stale_pid%d_%d.lock' % (holder, int(time.time()))))   # r48: archive, never delete
            log({'renew': 'stale_lock_archived', 'holder': holder, 'age_s': round(age)}); return 0
"""),
])

patch(STG / T.name, [
("""r = subprocess.run([str(PY), '-X', 'utf8', '-s', str(W / 'renew.py'), 'renew'], cwd=W, env=env, stdin=subprocess.DEVNULL,
                   timeout=300)
raise SystemExit(r.returncode)""", """# r48 (owner "맨날 고치라고 했는데"): detached, so a 10-20 min re-price is not killed at 300 s; renew.py's own pid-checked
# RENEW.lock prevents overlapping runs. Output goes to renew_log.jsonl (and renew_detached.log for crashes).
log = open(W / 'renew_detached.log', 'ab')
subprocess.Popen([str(PY), '-X', 'utf8', '-s', str(W / 'renew.py'), 'renew'], cwd=W, env=env, stdin=subprocess.DEVNULL,
                 stdout=log, stderr=log, close_fds=True,
                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
raise SystemExit(0)"""),
])
for p in (STG / 'renew.py', STG / T.name):
    print('staged', p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16])
