"""STAGE-ONLY permanent automation transport/safety for scope_restock_100 (NOT installed, no authority).

FIXTURE-ONLY ADMISSION: admission_tx/fixture_executor_run are a fixture interface, NOT production shared admission,
until the real owner-batch schema is accepted. advisory_candidate_readiness (alias newsku_readiness) trusts a
caller-asserted provenance string + hash, which is NOT official provenance proof: it always returns
authorization_verified=False, execution_allowed=False. The existing owned routing (OwnedReview) remains the only
authority; the parent must never enable execution from this result.

Engineering only: reject-only readiness, same-DB check-only status, shared global100 admission over ONE SQLite
transaction, fixed shared executor return-shape schema, SDK forge-testing seam. SKU selection and resale price
belong to the official market AI; nothing here chooses, defaults or substitutes them. A READY result means
"engineering preconditions met for this fixture/root", NEVER business success (business_success is always False).

- newsku_readiness(): actual new-SKU readiness (native permission path, checkout registry, price registry whose
  cost basis is the SAME accepted quote, market-AI resale >= cost, official artifact provenance + raw sha).
- db_check_only(): read-only (mode=ro) status of the original DB: init anchor, globalcap, unknown -> hold.
- admission_tx(): one `begin immediate` over the same DB summing ALL routes (original/amend/oneoff tables that
  exist); unknown liability or unknown table -> hold; recurring cadence >= 1800 s and unsold-per-SKU <= 1 are NOT
  weakened by owner-batch metadata, and oneoff metadata in a recurring request is refused (cadence bypass).
- OWNER_BATCH_INTERFACE: explicit request shape the owner-batch executor (other agent) may hand over; this module
  never executes it (no second live executor).
- fixture_executor_run(): SDK-shaped fixture executor proving the shared return schema with a FakeRPC; NOT a
  business tool and never wired to live money.
"""
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import scope_routing as sr

ORIGINAL_DB = '.kit/recurring_trade_100_v1.sqlite3'
ORIGINAL_INIT = '220c8154419839e0ba505ae653543794'
CAP_WEI = 100 * 10**18
CREDIT_WEI = 10**15
CADENCE_S = 1800
UNSOLD_PER_SKU_MAX = 1
ADMISSION_STATUS = 'fixture_interface_only_not_production_authority'
ROUND4_FEE_CREDITS = 210                      # official ROUND4 fee: net = rc*99//100 - 210
ALL_IN_COMPONENTS = frozenset({'fees', 'gas', 'storage'})
OFFICIAL_PROVENANCE = re.compile(r'official-market-ai:scope_restock_100[a-z]?')
# liability tables: (table, outcome table) -- every row without a confirmed outcome is UNKNOWN
ROUTE_TABLES = {'original': ('intents', 'outcomes'), 'amendment': ('amend_intents', 'amend_outcomes'),
                'oneoff': ('oneoff_intents', 'oneoff_outcomes')}
KNOWN_TABLES = {'authority', 'sqlite_sequence', 'market_decisions', 'amend_revocations', 'owned_invocations',
                'amend_authority', 'nonces', 'anchors', 'scope_amendment', 'snapshots'} | {t for p in ROUTE_TABLES.values() for t in p}
ONEOFF_META_KEYS = frozenset({'owner_batch', 'owner_batch_id', 'oneoff', 'batch_quantity', 'this_batch_only',
                              'quantity_override', 'cadence_override'})
EXEC_SCHEMA = 'shared100-exec-result-v1'
EXEC_KEYS = {'schema': str, 'status': str, 'reason': (str, type(None)), 'route': str, 'decision_id': (int, type(None)),
             'sku': (str, type(None)), 'units': int, 'total_wei': str, 'tx_hash': (str, type(None)), 'test': bool}
EXEC_STATUSES = frozenset({'ok', 'hold', 'refused', 'test_ok'})
OWNER_BATCH_INTERFACE = dict(
    schema='owner-batch-handoff-v1', route='oneoff',
    required={'owner_batch_id': 'str', 'sku': 'str (market-AI decided)', 'quantity': 'int>=1 (THIS BATCH ONLY)',
              'quote_id': 'str', 'total_wei': 'decimal str', 'owner_authorization_sha256': 'hex64'},
    rules=['admission via admission_tx(route="oneoff") in the SAME transaction/DB as recurring',
           'never counted as recurring cadence slot; recurring requests carrying these keys are refused',
           'unknown outcome halts all routes', 'returns EXEC_SCHEMA result'])


class Hold(Exception):
    pass


def _h(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ same-DB status (check-only)
def _tables(con):
    return {r[0] for r in con.execute("select name from sqlite_master where type='table'")}


def _snapshot(con):
    tables = _tables(con)
    auth = con.execute('select scope, init_id from authority').fetchall() if 'authority' in tables else []
    rows = []
    for route, (it, ot) in ROUTE_TABLES.items():
        if it not in tables:
            continue
        cols = {r[1] for r in con.execute(f'pragma table_info({it})')}
        qty = 'i.quantity' if 'quantity' in cols else '1'
        # no JOIN: each intent summed exactly once; >1 outcome row or non-confirmed -> UNKNOWN (fail closed)
        for r in con.execute(f'select i.id, i.sku, i.total_wei, i.created, {qty} from {it} i'):
            outs = [o[0] for o in con.execute(f'select status from {ot} where intent_id = ?', (r[0],))] \
                if ot in tables else []
            outcome = 'confirmed' if outs == ['confirmed'] else (
                'DUPLICATE_OUTCOME' if len(outs) > 1 else ((outs[0] if outs else None) or 'UNKNOWN'))
            rows.append(dict(route=route, id=r[0], sku=r[1], total_wei=int(r[2]), created=r[3],
                             outcome=outcome, quantity=r[4]))
    spent = sum(r['total_wei'] for r in rows)
    return dict(tables=sorted(tables), unknown_tables=sorted(tables - KNOWN_TABLES), authority=auth, rows=rows,
                spent_wei=spent, remaining_wei=CAP_WEI - spent,
                unknown=[(r['route'], r['id']) for r in rows if r['outcome'] != 'confirmed'],
                last_recurring_created=max((r['created'] for r in rows if r['route'] != 'oneoff'), default=None))


def db_check_only(db_path, expected_init=ORIGINAL_INIT):
    p = Path(db_path)
    if not p.is_file():
        return dict(ok=False, holds=['db_missing'], path=str(p))
    before = _h(p.read_bytes())
    con = sqlite3.connect(f'file:{p.as_posix()}?mode=ro', uri=True)
    try:
        s = _snapshot(con)
    finally:
        con.close()
    holds = []
    if [a[1] for a in s['authority']] != [expected_init]:
        holds.append('init_anchor_mismatch')
    if s['unknown_tables']:
        holds.append('unknown_liability_tables')
    if s['unknown']:
        holds.append('unknown_liability')
    if s['remaining_wei'] <= 0:
        holds.append('global_cap_exhausted')
    after = _h(p.read_bytes())
    return dict(ok=not holds, holds=holds, path=str(p), sha256_before=before, sha256_after=after,
                unchanged=before == after, spent_wei=str(s['spent_wei']), remaining_wei=str(s['remaining_wei']),
                unknown=s['unknown'], unknown_tables=s['unknown_tables'], init=[a[1] for a in s['authority']],
                intents=len(s['rows']), mode='check_only')


def migration_check(before_status, after_status):
    """Init-preservation/source-closure check between two db_check_only results (parent migration only)."""
    p = []
    if before_status.get('init') != [ORIGINAL_INIT] or after_status.get('init') != before_status.get('init'):
        p.append('init_not_preserved')
    if int(after_status.get('spent_wei', -1)) != int(before_status.get('spent_wei', -2)):
        p.append('liabilities_changed_by_migration')
    if after_status.get('intents') != before_status.get('intents'):
        p.append('intent_rows_changed_by_migration')
    return p


# ------------------------------------------------------------------ shared admission (one transaction)
def admission_tx(con, route, sku, total_wei, now, meta=None):
    """FIXTURE INTERFACE ONLY (ADMISSION_STATUS): not production authority until the real owner-batch schema is
    accepted. ONE `begin immediate` across all routes. Raises Hold; on success leaves the transaction OPEN for the caller's
    insert (caller commits). Never inserts itself (no authority here)."""
    meta = meta or {}
    if route not in ROUTE_TABLES:
        raise Hold('unknown_route')
    if route != 'oneoff' and set(meta) & ONEOFF_META_KEYS:
        raise Hold('oneoff_metadata_cadence_bypass_refused')
    if route != 'oneoff' and meta.get('quantity', 1) != 1:
        raise Hold('recurring_units_per_admission_is_1')
    if type(total_wei) is not int or total_wei <= 0:
        raise Hold('total_wei_invalid')
    con.execute('begin immediate')
    try:
        s = _snapshot(con)
        if [a[1] for a in s['authority']] != [ORIGINAL_INIT]:
            raise Hold('init_anchor_mismatch')
        if s['unknown_tables']:
            raise Hold('unknown_liability_tables')
        if s['unknown']:
            raise Hold('unknown_liability')
        if s['spent_wei'] + total_wei > CAP_WEI:
            raise Hold('global_cap')
        if route != 'oneoff':
            last = s['last_recurring_created']
            if last is not None and now - last < CADENCE_S:
                raise Hold('recurring_cadence')
            unsold = meta.get('unsold_units_for_sku')
            if type(unsold) is not int:
                raise Hold('unsold_inventory_unknown')
            if unsold >= UNSOLD_PER_SKU_MAX:
                raise Hold('unsold_per_sku_bound')
        return s
    except BaseException:
        con.rollback()
        raise


# ------------------------------------------------------------------ native permission (reject-only)
def _tiny_yaml(text):
    """Top-level `key: scalar` / `key: [a, b]` only; anything else (nesting, anchors, blocks) -> ValueError."""
    out = {}
    for ln in text.splitlines():
        s = ln.split('#', 1)[0].rstrip()
        if not s.strip():
            continue
        m = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*):[ \t]*(.*)', s)
        if not m or m.group(1) in out:
            raise ValueError('unparseable permission line')
        k, v = m.group(1), m.group(2).strip()
        if v.startswith('['):
            body = v[1:-1]
            if not v.endswith(']') or any(ch in body for ch in '[]{}'):
                raise ValueError('nested list')
            out[k] = [x.strip().strip('\'"') for x in body.split(',') if x.strip()]
        elif not v or v[0] in '{&*|>!-':
            raise ValueError('unsupported yaml')
        else:
            out[k] = v.strip('\'"')
    return out


def parse_permission(text, use_yaml=True):
    try:
        # Parent TRANSPORT correction: actual SDK metadata nests `permission`, with identity/wallet lists.
        # Decode the SDK's own supported subset; do not invent a different capability schema or install YAML.
        if re.search(r'^permission:\s*$', text, re.M):
            import sys
            sdk_dir = Path(__file__).resolve().parents[6] / 'scripts' / 'round4'
            sys.path.insert(0, str(sdk_dir))
            import forge_runner
            seen = set()
            section = None
            for line in text.splitlines():
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                m = re.fullmatch(r'(\s*)([A-Za-z_][A-Za-z0-9_]*):\s*(.*)', line)
                if not m:
                    return None
                indent, key, value = m.groups()
                if not indent:
                    section = key if not value else None
                token = (section if indent else None, key)
                if token in seen or (indent and section != 'permission'):
                    return None
                seen.add(token)
            native = forge_runner.parse_permission(text).get('permission')
            if not isinstance(native, dict):
                return None
            normalized = dict(native)
            normalized['identity'] = 'shop' if native.get('identity') == ['shop'] else None
            normalized['capabilities'] = native.get('wallet')
            return normalized
        if use_yaml:
            try:
                import yaml
            except ImportError:
                yaml = None
            if yaml is not None:
                return yaml.safe_load(text)
        return _tiny_yaml(text)
    except Exception:
        return None


def permission_problems(text, sku, use_yaml=True):
    """Exact checkout record + .tmp + .lock write grants, shop identity, sign_jwt capability, and NO pay."""
    p = parse_permission(text, use_yaml)
    if not isinstance(p, dict):
        return ['permission_yaml_unparseable']
    w = p.get('write')
    if not isinstance(w, list) or not all(isinstance(x, str) for x in w):
        return ['permission_write_list_invalid']
    holds, base = [], f'demand_checkout_records/{sku}.json'
    if base not in w:
        holds.append('checkout_record_ungranted')
    if not {base + '.tmp', base + '.lock'} <= set(w):
        holds.append('checkout_tmp_lock_ungranted')
    wal = p.get('wallet')
    wd = wal if isinstance(wal, dict) else {}
    ident = p.get('identity', wd.get('identity', wal if isinstance(wal, str) else None))
    if ident != 'shop':
        holds.append('shop_identity_missing')
    caps = p.get('capabilities', wd.get('capabilities'))
    if not isinstance(caps, list) or 'sign_jwt' not in caps:
        holds.append('sign_jwt_capability_missing')
    if (isinstance(caps, list) and any(str(c).lower() in ('pay', 'payment', 'send', 'transfer') for c in caps)) \
            or p.get('pay') or wd.get('pay'):
        holds.append('pay_capability_not_allowed')
    return holds


# ------------------------------------------------------------------ new-SKU readiness
def advisory_candidate_readiness(root, decision, provenance, raw_artifact, artifact_sha256, quote, catalog_row,
                                 db_status):
    """ADVISORY ONLY: provenance/hash are caller assertions, not official proof. ready=True means engineering
    preconditions only; authorization_verified/execution_allowed are always False."""
    """decision: parsed market-AI scope_decision (sku/obs/resale_credits/conditions, never edited here)."""
    holds = []
    if not isinstance(provenance, str) or not OFFICIAL_PROVENANCE.fullmatch(provenance):
        holds.append('decision_not_official_market_ai')
    if not isinstance(raw_artifact, (bytes, bytearray)) or _h(raw_artifact) != artifact_sha256:
        holds.append('official_raw_artifact_sha_mismatch')
    sku = decision.get('sku') if isinstance(decision, dict) else None
    if not isinstance(sku, str) or not sku:
        return dict(ready=False, holds=holds + ['decision_sku_missing'], business_success=False,
                    authorization_verified=False, execution_allowed=False, provenance_is_caller_assertion=True)
    if not isinstance(catalog_row, dict) or catalog_row.get('sku') != sku:
        holds.append('catalog_row_not_decided_sku')
    holds += sr.checkout_readiness(root, sku, catalog_row)
    perm = Path(root) / sr.GENERIC_CHECKOUT_PERMISSION
    if not perm.is_file():
        holds.append('native_permission_file_missing')
    else:
        holds += permission_problems(perm.read_text(encoding='utf-8'), sku)
    ok_quote = isinstance(quote, dict) and quote.get('sku') == sku and isinstance(quote.get('quote_id'), str) \
        and type(quote.get('credits')) is int and quote['credits'] > 0 and quote.get('accepted') is True
    if not ok_quote:
        holds.append('accepted_quote_required')
    try:
        reg = json.loads((Path(root) / sr.PRICE_BOUNDS).read_text(encoding='utf-8'))['skus'][sku]
    except (OSError, ValueError, KeyError, TypeError):
        reg = None
    if ok_quote and isinstance(reg, dict):
        if reg.get('cost_basis_quote_id') != quote['quote_id'] or reg.get('cost_basis_credits') != quote['credits']:
            holds.append('cost_basis_not_same_accepted_quote')
    rc = decision.get('resale_credits')
    if type(rc) is not int or rc <= 0:
        holds.append('market_ai_price_missing')
    elif ok_quote and rc < quote['credits']:
        holds.append('below_cost_resale')
    elif isinstance(reg, dict) and isinstance(reg.get('ceiling_credits'), (int, float)) and rc > reg['ceiling_credits']:
        holds.append('resale_above_registered_ceiling')
    if not isinstance(db_status, dict) or not db_status.get('ok'):
        holds.append('db_status_hold')
    # fee-inclusive, reject-only (never sets a price): all-in cost incl. fees/gas/storage of the accepted quote
    q = quote if isinstance(quote, dict) else {}
    ai, aw, inc = q.get('all_in_cost_credits'), q.get('all_in_wei'), q.get('all_in_includes')
    all_in_ok = type(ai) is int and ai > 0 and type(aw) is int and aw > 0 and isinstance(inc, (list, tuple)) \
        and ALL_IN_COMPONENTS <= set(inc)
    if not all_in_ok:
        holds.append('all_in_cost_missing')
    elif ok_quote and (aw < quote['credits'] * CREDIT_WEI or ai < quote['credits'] or ai * CREDIT_WEI < aw):
        holds.append('all_in_inconsistent')
    if all_in_ok and type(rc) is int and rc > 0 and not (rc * 99 // 100 - ROUND4_FEE_CREDITS > ai):
        holds.append('resale_net_not_above_all_in_cost')
    try:
        rem = int(db_status['remaining_wei'])
    except (TypeError, KeyError, ValueError):
        rem = None
    if rem is None:
        holds.append('remaining_unknown')
    elif (all_in_ok and aw > rem) or (ok_quote and quote['credits'] * CREDIT_WEI > rem):
        holds.append('global_cap')
    return dict(ready=not holds, holds=sorted(set(holds)), sku=sku, business_success=False,
                meaning='engineering_preconditions_only', authorization_verified=False, execution_allowed=False,
                provenance_is_caller_assertion=True)


newsku_readiness = advisory_candidate_readiness      # compatibility alias; still advisory only


# ------------------------------------------------------------------ shared executor schema + SDK seam
def exec_result(status, route='recurring', reason=None, decision_id=None, sku=None, units=0, total_wei=0,
                tx_hash=None, test=False):
    return dict(schema=EXEC_SCHEMA, status=status, reason=reason, route=route, decision_id=decision_id, sku=sku,
                units=units, total_wei=str(total_wei), tx_hash=tx_hash, test=test)


def validate_exec_result(r):
    p = []
    if not isinstance(r, dict) or set(r) != set(EXEC_KEYS):
        return ['keys']
    for k, t in EXEC_KEYS.items():
        if not isinstance(r[k], t) or (isinstance(r[k], bool) and (t is int or (isinstance(t, tuple) and int in t))):
            p.append(f'type:{k}')
    if p:
        return p
    if r['schema'] != EXEC_SCHEMA:
        p.append('schema')
    if r['status'] not in EXEC_STATUSES:
        p.append('status')
    if not re.fullmatch(r'0|[1-9][0-9]*', r['total_wei']):
        p.append('total_wei')
    if r['status'] == 'ok' and (r['units'] < 1 or not r['tx_hash'] or r['test']):
        p.append('ok_requires_units_tx_nontest')
    if r['status'] == 'test_ok' and (not r['test'] or r['tx_hash'] is not None or r['units'] != 0):
        p.append('test_ok_must_be_inert')
    if r['status'] in ('hold', 'refused') and not r['reason']:
        p.append('reason_required')
    return p


def fixture_executor_run(args, kit, db_path=None, rpc=None, now=None):
    """SDK-shaped FIXTURE executor (run(args, kit)). Forge testing calls run({}, kit) / run(None, kit) with
    kit.testing: answer an inert explicit test result BEFORE live-args validation (never 'invalid_args')."""
    if getattr(kit, 'testing', False) and not args:
        return exec_result('test_ok', reason=None, test=True)
    if not isinstance(args, dict) or not args:
        return exec_result('refused', reason='invalid_args')
    need = ('route', 'sku', 'decision_id', 'quote_id', 'total_wei')
    if any(k not in args for k in need) or type(args['total_wei']) is not int:
        return exec_result('refused', reason='invalid_args')
    route, sku = args['route'], args['sku']
    con = sqlite3.connect(db_path, isolation_level=None)
    try:
        try:
            admission_tx(con, route, sku, args['total_wei'], now, meta=args.get('meta'))
        except Hold as e:
            return exec_result('hold', route=route, reason=str(e), decision_id=args['decision_id'], sku=sku)
        tbl = ROUTE_TABLES[route][0]
        cur = con.execute(f'insert into {tbl}(cycle_id, sku, quote_id, total_wei, status, created) '
                          'values (?, ?, ?, ?, ?, ?)', (f"fx-{args['quote_id']}", sku, args['quote_id'],
                                                        str(args['total_wei']), 'PENDING', now))
        con.execute('commit')
        iid = cur.lastrowid
    finally:
        con.close()
    try:
        tx = rpc.pay(args['quote_id'], args['total_wei'])          # FakeRPC only in this stage
    except Exception as e:                                          # outcome UNKNOWN -> halts all routes
        return exec_result('hold', route=route, reason=f'outcome_unknown:{type(e).__name__}',
                           decision_id=args['decision_id'], sku=sku)
    con = sqlite3.connect(db_path)
    try:
        con.execute(f'insert into {ROUTE_TABLES[route][1]}(intent_id, status, tx_hash, recorded) values (?,?,?,?)',
                    (iid, 'confirmed', tx, now))
        con.commit()
    finally:
        con.close()
    return exec_result('ok', route=route, decision_id=args['decision_id'], sku=sku,
                       units=args.get('meta', {}).get('quantity', 1), total_wei=args['total_wei'], tx_hash=tx)
