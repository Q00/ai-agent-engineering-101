"""Owned isolated snapshot proposal stage for adaptive selling prices (user message 1575301022505508996).

The price choice is made ONLY by the frozen market-authored source frozen/adaptive_price_refresh@4.logic.py
(byte copy of tools/.deprecated/adaptive_price_refresh@4/logic.py, sha256 pinned below). Owned code here:
  collect_ledger   - original raw public ledger rows, bounded pages, dedup, gap/link/partial-progress status
  collect_inventory- authenticated inventory via the official shop_inventory_read tool (or equivalent reader)
  firewall         - factual eligibility only (paid settle, round, exact SKU, current grade, offered warranty,
                     own/diagnostic/bad/future/stale, event-time food life under v4's OWN tolerance), exact floats
  run_native       - unchanged v4 in a subprocess + temp workspace (price_snapshot_child.py)
  guard            - accept the native integer unchanged or reject it; never clamp, substitute or retry
  publish / read_accepted - atomic proposal file; reader requires a parent activation pinning the whole closure.
Parameters are v4's own defaults (params={}); they are agent/model-selected experimental values, not owner-picked
and not claimed market-optimal."""
import copy
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
KIT_DIR = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'scripts', 'round4'))
SOURCE = os.path.join(HERE, 'frozen', 'adaptive_price_refresh@4.logic.py')
SOURCE_SHA256 = '0ee41d16dd9832e3ed2186f00a5067a5f557a735a8d633362366bdc3cdfa071b'
CHILD = os.path.join(HERE, 'price_snapshot_child.py')
BOUNDS = 'adaptive_price_bounds.json'
LEDGER_CACHE = 'price_snapshot_ledger.json'
PROPOSAL = 'adaptive_price_proposal.json'
ACTIVATION = 'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json'
PROPOSAL_SCHEMA, LEDGER_SCHEMA, ACTIVATION_SCHEMA = \
    'adaptive-price-proposal-v1', 'price-snapshot-ledger-v1', 'adaptive-price-snapshot-activation-v1'
SANDBOX_MARKET = 'http://snapshot-sandbox.invalid'
# v4's own defaults (frozen source lines 59 and 80), mirrored ONLY so the firewall can pre-check exact-float
# rows; they are passed to v4 unchanged (params={}), so v4 re-applies its own rule on the integer view.
NATIVE_WINDOW_SECONDS, NATIVE_LIFE_TOLERANCE_SECONDS = 604800, 86400
MAX_PERCENT, MAX_CREDITS = 50, 10 ** 7
CHILD_TIMEOUT = 60


def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(path):
    with open(path, 'rb') as f:
        return sha_bytes(f.read())


def is_num(v):
    return type(v) in (int, float) and math.isfinite(v)


def strict_load(path):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate_key')
            d[k] = v
        return d

    def const(x):
        raise ValueError('non_finite')
    with open(path, encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=pairs, parse_constant=const)


def atomic_write(path, obj):
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---------------------------------------------------------------- no-loss floor (owned, closed form)

def owned_floor(cost, fee):
    """Smallest integer price p with p - ceil(p*k/100) - fixed >= cost. Exact rationals, bounded scan."""
    k, f = fee.get('percent_ceil'), fee.get('fixed')
    if not (type(k) is int and type(f) is int and 0 <= k < MAX_PERCENT and 0 <= f <= MAX_CREDITS
            and is_num(cost) and 0 < cost <= MAX_CREDITS):
        raise ValueError('fee_or_cost_out_of_range')
    c = Fraction(cost)
    start = math.ceil((c + f) * 100 / (100 - k))       # necessary lower bound since net(p) <= p(1-k/100)-f
    for p in range(start, start + 4):                   # k < 50 -> at most 2 steps above the bound
        if p - (-(-p * k // 100)) - f >= c:
            return p
    raise ValueError('floor_not_converged')


def load_bounds(root):
    b = strict_load(os.path.join(root, BOUNDS))
    if not (isinstance(b, dict) and b.get('schema') == 'adaptive-price-bounds-v1' and b.get('currency') == 'credits'
            and b.get('below_cost_liquidation') is False and isinstance(b.get('skus'), dict) and b['skus']
            and isinstance(b.get('seller_fee'), dict) and isinstance(b.get('ledger'), dict)
            and type(b['ledger'].get('round')) is int and type(b.get('max_policy_age_seconds')) is int):
        raise ValueError('bounds_invalid')
    for s in b['skus'].values():
        if not (isinstance(s, dict) and isinstance(s.get('unit'), str) and s.get('kind') in ('food', 'goods')
                and type(s.get('offered_warranty_hours')) is int and type(s.get('ceiling_credits')) is int
                and is_num(s.get('all_in_cost_credits')) and is_num(s.get('cost_upper_bound_credits', 0))):
            raise ValueError('bounds_invalid')
    return b


def sku_floor(b, sku):
    s = b['skus'][sku]
    return owned_floor(max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee'])


# ---------------------------------------------------------------- 1. transport

def collect_ledger(root, fetch, url, page_limit=500, max_pages=30):
    """Append ORIGINAL raw rows (every event kind) after the cached cursor. fetch(url, params)->list.
    Partial progress is saved after each page. Linked prev/hash is recorded as continuity only, never as
    independent authenticity."""
    path = os.path.join(root, LEDGER_CACHE)
    lock = path + '.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return {'state': 'busy'}
    try:
        try:
            st = strict_load(path)
            if st.get('schema') != LEDGER_SCHEMA:
                raise ValueError
            # Parent live-API regression: after=-1 yields a recent tail, not genesis.
            if st.get('rows') and st['rows'][0].get('seq') != 1:
                raise ValueError('unproven_ledger_origin')
            if not st.get('rows') and st.get('cursor') != 0:
                raise ValueError('invalid_empty_origin')
        except (OSError, ValueError):
            st = {'schema': LEDGER_SCHEMA, 'url': url, 'cursor': 0, 'head_hash': None, 'rows': [],
                  'gaps': [], 'link_breaks': [], 'conflicts': []}
        if st.get('url') != url:
            return {'state': 'url_mismatch'}
        seen = {r['seq']: r.get('hash') for r in st['rows']}
        st.update(complete=False, error=None, pages=0, hash_linked_not_independently_authenticated=True)
        for _ in range(max_pages):
            try:
                rows = fetch(url, {'after': st['cursor'], 'limit': page_limit})
            except Exception as e:
                st['error'] = 'fetch:%s' % type(e).__name__
                break
            if not isinstance(rows, list):
                st['error'] = 'not_a_list'
                break
            st['pages'] += 1
            if not rows:
                st['complete'] = True
                break
            bad = False
            for r in sorted((r for r in rows if isinstance(r, dict) and type(r.get('seq')) is int),
                            key=lambda r: r['seq']):
                if r['seq'] in seen:
                    if seen[r['seq']] != r.get('hash'):
                        st['conflicts'].append(r['seq'])
                    continue
                if r['seq'] <= st['cursor']:
                    continue
                if st['cursor'] >= 0 and r['seq'] != st['cursor'] + 1:
                    st['gaps'].append([st['cursor'] + 1, r['seq'] - 1])
                if st['head_hash'] is not None and r.get('prev') != st['head_hash']:
                    st['link_breaks'].append(r['seq'])
                st['rows'].append(r)
                seen[r['seq']] = r.get('hash')
                st['cursor'], st['head_hash'] = r['seq'], r.get('hash')
            bad = len(rows) != sum(1 for r in rows if isinstance(r, dict) and type(r.get('seq')) is int)
            if bad:
                st['error'] = 'malformed_rows'
            atomic_write(path, st)                      # partial progress survives a later page failure
            if bad:
                break
        else:
            st['error'] = 'max_pages_reached'
        st['fetched_at'] = time.time()
        atomic_write(path, st)
        return dict(st, state='ok')
    finally:
        os.close(fd)
        try:
            os.unlink(lock)
        except FileNotFoundError:
            pass


def collect_inventory(read):
    """read() -> output of the official shop_inventory_read tool: {'status':200,'inventory':{units:[...]}}."""
    try:
        out = read()
    except Exception as e:
        return {'ok': False, 'error': 'read:%s' % type(e).__name__, 'fetched_at': time.time()}
    inv = out.get('inventory') if isinstance(out, dict) and out.get('status') == 200 else None
    if not (isinstance(inv, dict) and isinstance(inv.get('units'), list)):
        return {'ok': False, 'error': 'inventory_unavailable', 'fetched_at': time.time()}
    return {'ok': True, 'raw': inv, 'raw_sha256': sha_bytes(canon(inv)), 'fetched_at': time.time()}


def served_inventory(raw):
    """Value-identical type view for v4 (which accepts only int expiries): integral float expires_at -> int.
    Non-integral expiries are left unchanged (v4 then cannot use food evidence; guard rejects that SKU)."""
    inv = copy.deepcopy(raw)
    for u in inv.get('units', []):
        ex = u.get('expires_at') if isinstance(u, dict) else None
        if type(ex) is float and math.isfinite(ex) and ex.is_integer():
            u['expires_at'] = int(ex)
    return inv


# ---------------------------------------------------------------- 2. factual firewall

def _bound_unit(b, sku, units, now):
    s = b['skus'][sku]
    u = next((u for u in units if isinstance(u, dict) and u.get('unit') == s['unit']), None)
    if u is None or u.get('sku') != sku:
        return None, 'bound_unit_not_in_inventory'
    if u.get('grade') not in ('A', 'B', 'C'):
        return None, 'unit_grade_invalid'
    if s['kind'] == 'food':
        ex = u.get('expires_at')
        if not is_num(ex) or ex <= now:
            return None, 'unit_expired_or_no_expiry'
        if not float(ex).is_integer():
            return None, 'unit_expiry_non_integral'
    return u, None


def firewall(b, raw_rows, units, now, own_shops=()):
    """Per SKU: the bound unit + v4-shaped rows for exactly the factually eligible observations.
    now is the integer clock handed to v4. Timestamps are checked as exact floats BEFORE the integer view:
    v4 ts = ceil(ts) (never turns a future row past or a stale row fresh); expiries pass only if integral."""
    rnd = b['ledger']['round']
    own = set(own_shops) | set(b.get('exclude_shops') or [])
    diag_buyers = set(b.get('exclude_buyers') or [])
    out = {}
    for sku, s in b['skus'].items():
        unit, why = _bound_unit(b, sku, units, now)
        res = {'unit': unit, 'unit_reject': why, 'rows': [], 'passed_seqs': [], 'excluded': {}}
        out[sku] = res
        if unit is None:
            continue
        tol = s.get('life_tolerance_seconds', NATIVE_LIFE_TOLERANCE_SECONDS)

        def drop(reason, r):
            res['excluded'].setdefault(reason, []).append(r.get('seq'))
        for r in raw_rows:
            d = r.get('data') if isinstance(r, dict) else None
            if not isinstance(d, dict) or d.get('sku') != sku:
                continue
            ts, amount = r.get('ts'), d.get('amount')
            if r.get('kind') != 'settle':
                drop('not_paid_settle', r)
            elif r.get('round') != rnd:
                drop('other_round', r)
            elif type(amount) is not int or amount <= 0 or not is_num(ts):
                drop('bad_row', r)
            elif ts > now:
                drop('future', r)
            elif now - ts > NATIVE_WINDOW_SECONDS:
                drop('stale', r)
            elif d.get('shop') in own:
                drop('own_shop', r)
            elif d.get('buyer') in diag_buyers or d.get('diagnostic') or d.get('test'):
                drop('diagnostic', r)
            elif d.get('grade') != unit['grade']:
                drop('wrong_grade', r)
            elif type(d.get('warranty_hours')) is not int or d['warranty_hours'] != s['offered_warranty_hours']:
                drop('wrong_warranty', r)
            elif s['kind'] == 'food' and not is_num(d.get('expires_at')):
                drop('bad_row', r)
            elif s['kind'] == 'food' and d['expires_at'] - ts <= 0:
                drop('expired_at_event', r)
            elif s['kind'] == 'food' and abs((d['expires_at'] - ts) - (unit['expires_at'] - now)) > tol:
                drop('life_outside_native_tolerance', r)
            elif s['kind'] == 'food' and not float(d['expires_at']).is_integer():
                drop('row_expiry_non_integral_conservative', r)
            else:
                row = {'seq': r.get('seq'), 'ts': math.ceil(ts), 'amount': amount, 'sku': sku,
                       'grade': d['grade'], 'kind': s['kind'], 'seller': d.get('shop')}
                if s['kind'] == 'food':
                    row['expires_at'] = int(d['expires_at'])
                res['rows'].append(row)
                res['passed_seqs'].append(r.get('seq'))
    return out


def native_args(b, fw, now, ledger):
    """v4's argument contract: flattened SKU map + seller_fee + params, flattened rows, ledger metadata."""
    flat = {'seller_fee': dict(b['seller_fee']), 'params': {}}
    for sku, s in b['skus'].items():
        flat[sku] = {k: s[k] for k in ('all_in_cost_credits', 'cost_upper_bound_credits',
                                         'offered_warranty_hours', 'life_tolerance_seconds') if k in s}
    rows = [r for sku in fw for r in fw[sku]['rows']]
    return {'bounds': flat, 'data': rows, 'now': now,
            'ledger': {'cursor': ledger.get('cursor'), 'head_hash': ledger.get('head_hash'),
                       'gap': bool(ledger.get('gaps')), 'error': ledger.get('error')}}


# ---------------------------------------------------------------- 3. isolated native execution

def run_native(args, inventory, source=SOURCE, source_sha256=SOURCE_SHA256, timeout=CHILD_TIMEOUT):
    with tempfile.TemporaryDirectory(prefix='price-snapshot-') as work:
        req = {'source': os.path.abspath(source), 'source_sha256': source_sha256, 'workdir': work,
               'kit_dir': KIT_DIR, 'market': SANDBOX_MARKET, 'inventory': inventory, 'args': args}
        try:
            p = subprocess.run([sys.executable, '-I', CHILD], input=json.dumps(req), capture_output=True,
                               text=True, encoding='utf-8', timeout=timeout, cwd=work)
        except subprocess.TimeoutExpired:
            return {'state': 'timeout'}
        try:
            res = json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {'state': 'child_failed', 'returncode': p.returncode, 'stderr': p.stderr[-2000:]}
        res['returncode'] = p.returncode
        return res


# ---------------------------------------------------------------- 4. guard + publish

def guard(b, fw, native, ledger, inv, now):
    """Accept each native integer exactly as produced, or reject it. Returns (accepted, rejected)."""
    accepted, rejected = {}, {}
    stage = None
    if ledger.get('state') != 'ok' or not ledger.get('complete') or ledger.get('error'):
        stage = 'ledger_incomplete'
    elif ledger.get('gaps') or ledger.get('link_breaks') or ledger.get('conflicts'):
        stage = 'ledger_gap_or_link_break'
    elif not inv.get('ok'):
        stage = 'inventory_failure'
    elif native.get('state') != 'ran' or native.get('native_error'):
        stage = 'native_not_run:%s' % (native.get('native_error') or native.get('state'))
    out = native.get('native_output') if stage is None else None
    if stage is None and not (isinstance(out, dict) and out.get('state') == 'ok' and isinstance(out.get('prices'), dict)):
        stage = 'native_rejected:%s' % (out or {}).get('reason', (out or {}).get('state'))
    if stage is None:
        try:
            cache = json.loads(native.get('native_cache') or 'null')
        except ValueError:
            cache = None
        if not isinstance(cache, dict) or cache.get('generated_at') != now \
                or cache.get('prices') != out['prices']:
            stage = 'native_cache_not_this_run'           # stale-cache resurrection or busy save
    for sku, s in b['skus'].items():
        if stage:
            rejected[sku] = stage
            continue
        e, unit = out['prices'].get(sku), fw[sku]['unit']
        try:
            floor = sku_floor(b, sku)
        except ValueError as x:
            rejected[sku] = 'floor:%s' % x
            continue
        if fw[sku]['unit_reject']:
            why = fw[sku]['unit_reject']
        elif not isinstance(e, dict):
            why = 'no_native_price'
        elif type(e.get('price')) is not int:
            why = 'price_not_int'
        elif e.get('unit') != s['unit']:
            why = 'native_unit_mismatch'
        elif e.get('grade') != unit['grade']:
            why = 'native_grade_mismatch'
        elif e.get('basis') not in ('market', 'fallback'):
            why = 'basis_unknown'
        elif e['basis'] == 'market' and not set(e.get('sample_seqs') or []) <= set(fw[sku]['passed_seqs']):
            why = 'native_sample_outside_firewall'
        elif e['price'] < floor:
            why = 'below_owned_no_loss_floor'
        elif e['price'] > s['ceiling_credits']:
            why = 'above_parent_ceiling'
        else:
            why = None
        if why:
            rejected[sku] = {'reason': why, 'native_entry_unchanged': e, 'owned_floor': floor}
            continue
        accepted[sku] = {
            'price': e['price'], 'unit': s['unit'], 'grade': unit['grade'],
            'warranty_hours': s['offered_warranty_hours'], 'basis': e['basis'],
            'basis_label': 'settlement_evidence_q25_median' if e['basis'] == 'market'
            else 'cost_fee_floor_fallback_not_settlement_evidence',
            'owned_floor': floor, 'ceiling': s['ceiling_credits'],
            'native_sample_seqs': e.get('sample_seqs'), 'firewall_passed_seqs': fw[sku]['passed_seqs'],
            'firewall_excluded': fw[sku]['excluded'], 'native_entry_unchanged': e}
    return accepted, rejected


def run_stage(root, ledger_fetch, inventory_read, now=None, own_shops=(), source=SOURCE,
              source_sha256=SOURCE_SHA256):
    """One proposal cycle. Always publishes the latest outcome (a rejected run supersedes an older accepted one)."""
    b = load_bounds(root)
    lg = b['ledger']
    ledger = collect_ledger(root, ledger_fetch, lg['url'], lg.get('page_limit', 500), lg.get('max_pages_per_refresh', 30))
    inv = collect_inventory(inventory_read)
    return propose(root, b, ledger, inv, now, own_shops, source, source_sha256)


def propose(root, b, ledger, inv, now=None, own_shops=(), source=SOURCE, source_sha256=SOURCE_SHA256):
    now = int(math.floor(time.time() if now is None else now))
    units = inv['raw']['units'] if inv.get('ok') else []
    fw = firewall(b, ledger.get('rows', []), units, now, own_shops)
    args = native_args(b, fw, now, ledger)
    served = served_inventory(inv['raw']) if inv.get('ok') else None
    native = run_native(args, served, source, source_sha256)
    accepted, rejected = guard(b, fw, native, ledger, inv, now)
    rec = {
        'schema': PROPOSAL_SCHEMA, 'status': 'accepted' if accepted else 'rejected', 'generated_at': now,
        'prices': accepted, 'rejected': rejected,
        'ledger_status': {k: ledger.get(k) for k in ('state', 'cursor', 'head_hash', 'complete', 'error', 'gaps',
                                                     'link_breaks', 'conflicts', 'pages')},
        'ledger_hash_linked_not_independently_authenticated': True,
        'inventory_status': {k: inv.get(k) for k in ('ok', 'error', 'fetched_at')},
        'raw_native_output': native.get('native_output'), 'native_network_calls': native.get('network_calls'),
        'hashes': {
            'raw_native_output_sha256': sha_bytes(canon(native.get('native_output'))),
            'raw_native_cache_sha256': sha_bytes((native.get('native_cache') or '').encode()),
            'input_ledger_rows_sha256': sha_bytes(canon(ledger.get('rows', []))),
            'input_inventory_raw_sha256': inv.get('raw_sha256'),
            'served_inventory_sha256': sha_bytes(canon(served)),
            'native_args_sha256': sha_bytes(canon(args)),
            'original_bounds_sha256': sha_file(os.path.join(root, BOUNDS)),
            'producer_source_sha256': source_sha256,
            'adapter_sha256': sha_file(os.path.abspath(__file__)),
            'child_sha256': sha_file(CHILD)},
        'owned_provenance_corrections': {
            'native_remaining_hours': 'v4 reports seconds under this name; not authoritative',
            'native_fresh_flag': 'v4 sets fresh=bool(rows); freshness here = ledger_status + inventory_status',
            'native_bounds_sha256': 'v4 hashes the flattened args view; authoritative is hashes.original_bounds_sha256',
            'integer_view': 'v4 sees ts=ceil(exact ts) and integral expiries as int after exact-float firewall',
            'parameters': 'v4 native defaults (params={}); agent/model-selected experimental, not owner-picked'},
    }
    atomic_write(os.path.join(root, PROPOSAL), rec)
    return rec


# ---------------------------------------------------------------- 5. reader (consumers)

def closure_hashes(root):
    return {'adapter_sha256': sha_file(os.path.abspath(__file__)), 'child_sha256': sha_file(CHILD),
            'producer_source_sha256': sha_file(SOURCE), 'original_bounds_sha256': sha_file(os.path.join(root, BOUNDS))}


def read_accepted(root, now=None, grades=None):
    """{sku: price} only under an exact parent activation pinning the closure; {} on any fault."""
    now = time.time() if now is None else now
    try:
        a = strict_load(os.path.join(root, ACTIVATION))
        pins = closure_hashes(root)
        if not (isinstance(a, dict) and a.get('schema') == ACTIVATION_SCHEMA and a.get('accepted') is True
                and pins['producer_source_sha256'] == SOURCE_SHA256
                and all(a.get(k) == v for k, v in pins.items())):
            return {}
        b = load_bounds(root)
        p = strict_load(os.path.join(root, PROPOSAL))
        h = p.get('hashes') or {}
        if p.get('schema') != PROPOSAL_SCHEMA or p.get('status') != 'accepted' \
                or any(h.get(k) != v for k, v in pins.items()):
            return {}
        t = p.get('generated_at')
        if not is_num(t) or t > now + 60 or now - t > b['max_policy_age_seconds']:
            return {}
    except (OSError, ValueError, AttributeError):
        return {}
    out = {}
    for sku, e in (p.get('prices') or {}).items():
        s = b['skus'].get(sku)
        try:
            ok = s is not None and isinstance(e, dict) and type(e.get('price')) is int \
                and sku_floor(b, sku) <= e['price'] <= s['ceiling_credits'] and e.get('unit') == s['unit'] \
                and e.get('warranty_hours') == s['offered_warranty_hours'] and e.get('grade') in ('A', 'B', 'C') \
                and (grades is None or grades.get(e['unit']) == e['grade'])
        except ValueError:
            ok = False
        if ok:
            out[sku] = e['price']
    return out


def main(argv):
    """Offline stage from stdin: {"ledger_rows":[raw...], "inventory":{units:[...]}, "now":int, "own_shops":[...],
    "ledger_complete":true}. Writes <root>/adaptive_price_proposal.json; prints the record."""
    root = argv[1] if len(argv) > 1 else HERE
    req = json.loads(sys.stdin.read())
    rows = req['ledger_rows']
    ledger = {'state': 'ok', 'rows': rows, 'complete': bool(req.get('ledger_complete')), 'error': None,
              'gaps': [[x['seq'] + 1, y['seq'] - 1] for x, y in zip(rows, rows[1:]) if y['seq'] != x['seq'] + 1],
              'link_breaks': [y['seq'] for x, y in zip(rows, rows[1:]) if y.get('prev') != x.get('hash')],
              'conflicts': [], 'cursor': rows[-1]['seq'] if rows else -1,
              'head_hash': rows[-1].get('hash') if rows else None}
    inv = collect_inventory(lambda: {'status': 200, 'inventory': req['inventory']})
    rec = propose(root, load_bounds(root), ledger, inv, req.get('now'), req.get('own_shops') or ())
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    return 0 if rec['status'] == 'accepted' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
