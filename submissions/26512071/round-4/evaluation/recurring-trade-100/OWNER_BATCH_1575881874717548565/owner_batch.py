"""Owner finite batch amendment (owner message 1575881874717548565) — STAGED, not applied to production.

Separate, explicitly versioned batch amendment in the SAME sqlite (.kit/recurring_trade_100_v1.sqlite3, original
init_id). It never drops/alters an existing table or trigger: it only ADDS batch tables and ADDS triggers on the old
`intents` / `amend_intents` tables so the old routes also count batch liabilities (unresolved, all-in cap, spacing,
quote/nonce reuse). Inside ONE finite lease, sequential same-SKU units are admitted without the per-review 1800 s
spacing between batch units, but the FIRST batch unit must still be >= 1800 s after the last original/amend admission
and old routes must stay >= 1800 s after the last batch admission (original periodic spacing preserved).

Code is reject-only: SKU / quantity / resale price come from the MARKET AI decision object (owner server nonce + TTL,
catalog/demand source binding, raw invocation capture). Code never chooses.
"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sqlite3
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BATCH_ID = 'owner-batch-1575881874717548565'
BATCH_SCHEMA_VERSION = 'owner-finite-batch-amendment-v1'
ORIGINAL_INIT_ID = '220c8154419839e0ba505ae653543794'
DB_REL = '.kit/recurring_trade_100_v1.sqlite3'
CAP_WEI = 100 * 10**18
# ROLLING_SALE r12 (owner chat 2026-12-02 "+100 (총 200)"): owner-raised all-in lifetime cap. CAP_WEI stays the ORIGINAL
# anchor; LIFETIME_WEI is effective only after install_cap() swapped the DB guard triggers (see lifetime_cap_wei).
LIFETIME_PREV_WEI = 200 * 10**18
# ROLLING_SALE r26 (owner chat 2026-12-03 "예산 300으로 올려줘"): second owner raise PREV -> LIFETIME, effective only
# after install_cap2() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME2_WEI = 300 * 10**18
# ROLLING_SALE r32 (owner chat 2026-12-06 "500까지 하자"): third owner raise LIFETIME2 -> LIFETIME, effective only after
# install_cap3() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME3_WEI = 500 * 10**18
# ROLLING_SALE r33 (owner chat 2026-12-06 "예산 1000까지 올려"): fourth owner raise LIFETIME3 -> LIFETIME, effective only
# after install_cap4() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME4_WEI = 1000 * 10**18
# ROLLING_SALE r46 (owner chat 2026-12-08 "한도 올려" -> "2,000 tOKRW"): fifth owner raise LIFETIME4 -> LIFETIME, effective
# only after install_cap5() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME_WEI = 2000 * 10**18
# ROLLING_SALE r13 (owner chat "예, 고쳐줘"): a native hold decision's units are bought in lots of up to LOT_MAX per
# payment (one quote / tx / batch_units row / hold receipt). Fixture or sell-ready paths keep one unit per payment.
LOT_MAX = 5


def lot_plan(qty, lots):
    """r13: payment sizes for qty units: [5, 5, 2] for 12 when lots are enabled, else [1] * qty."""
    if not lots:
        return [1] * qty
    return [LOT_MAX] * (qty // LOT_MAX) + ([qty % LOT_MAX] if qty % LOT_MAX else [])
CREDIT_WEI = 10**15
REVIEW_SECONDS = 1800
# no arbitrary unit ceiling: every unit costs >= 1 credit, so the lifetime cap itself bounds any finite batch
MAX_FINITE_UNITS = CAP_WEI // CREDIT_WEI
DECISION_SCHEMA = 'owner-batch-market-decision-v1'
DECISION_PROVENANCE = 'owned-invocation-capture:operatorclient->Mind'
# r47 (owner chat 2026-12-09 "생필품 매입(B)"): the public-ledger market sell-through summary is owner-approved demand evidence
DEMAND_KINDS_OK = frozenset({'customer_request', 'market_sellthrough'})
DEMAND_KINDS_REFUSED = frozenset({'purchase_refusal', 'seller_ad', 'past_settlement'})
DECISION_KEYS = frozenset({'schema', 'lease_id', 'server_nonce', 'catalog_snapshot_sha256', 'demand_source_sha256',
                           'demand_source_id', 'demand_kind', 'sku', 'customer_explicit_qty', 'customer_conditions',
                           'proposed_purchase_qty', 'proposed_purchase_qty_label', 'resale_credits', 'rationale'})
QTY_LABEL = 'inventory_estimate_not_customer_order'


class Halt(Exception):
    """Batch stops; nothing further is admitted. Message is the exact reason."""


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else canon(b)).hexdigest()


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# reuse the verified reject-only quote gate bytes (no Opus-authored pricing policy)
nt = _load('owner_batch_native_transport', HERE / 'native_transport.py')
QUOTE_GATE_PATH = HERE.parent / 'SCOPE_EXPANSION_1575830041672032368' / 'scope_quote_gate.py'
qg = _load('owner_batch_quote_gate', QUOTE_GATE_PATH)
assert qg.CAP_WEI == CAP_WEI and qg.CREDIT_WEI == CREDIT_WEI


# ---- exact wei arithmetic in SQLite (split at 10**12; 1e20 overflows int64)
_E12 = 10**12
CAP_HI = CAP_WEI // _E12


def _hi(x):
    return f"(case when length({x}) > 12 then cast(substr({x}, 1, length({x}) - 12) as integer) else 0 end)"


def _lo(x):
    return f"cast(substr({x}, -12) as integer)"


# AUTOBUY_RESUME_20261202: a batch unit with an evidence-bound void row (never signed, chain-verified) is neither
# spent nor unresolved. Only DBs that ran install_voids() get the void-aware trigger text (voids=True).
_VOID_X = "not exists(select 1 from batch_voids v where v.unit_id = x.id)"
# AUTOBUY_FOODRECON_20261202: a signed unit with an evidence-bound reconcile row (chain SUCCESS, exact tx/value/nonce,
# unit in shop inventory) is resolved. It stays SPENT. Only DBs that ran install_reconciles() get this trigger text.
_RECON_X = "not exists(select 1 from batch_reconciles r where r.unit_id = x.id)"


def _live(t, voids):
    return f" x where {_VOID_X}" if voids and t == 'batch_units' else ''


def _exceeds(tables, new, voids=False, cap_hi=CAP_HI):
    h = ' + '.join([f"(select coalesce(sum({_hi('total_wei')}), 0) from {t}{_live(t, voids)})" for t in tables]
                   + [_hi(new)])
    lo = ' + '.join([f"(select coalesce(sum({_lo('total_wei')}), 0) from {t}{_live(t, voids)})" for t in tables]
                    + [_lo(new)])
    return f"(({h}) + ({lo}) / {_E12} > {cap_hi} or (({h}) + ({lo}) / {_E12} = {cap_hi} and ({lo}) % {_E12} > 0))"


def _unresolved(pairs, voids=False, recons=False):
    return '(' + ' or '.join(f"exists(select 1 from {i} x where not exists(select 1 from {o} y where y.intent_id = x.id "
                              f"and y.status = 'confirmed')"
                              + (f" and {_VOID_X}" if voids and i == 'batch_units' else '')
                              + (f" and {_RECON_X}" if recons and i == 'batch_units' else '') + ")"
                              for i, o in pairs) + ')'


def _cross(t, new='new'):
    return (f"exists(select 1 from {t} x where x.quote_id = {new}.quote_id "
            f"or (x.address = {new}.address and x.chain_id = {new}.chain_id and x.nonce = {new}.nonce))")


def _close(t, new='new'):
    return f"exists(select 1 from {t} x where x.created > {new}.created - {REVIEW_SECONDS})"


def batch_ddl(has_amend, voids=False, recons=False, cap_wei=CAP_WEI):
    old = ['intents'] + (['amend_intents'] if has_amend else [])
    pairs = [('intents', 'outcomes')] + ([('amend_intents', 'amend_outcomes')] if has_amend else [])
    allp = pairs + [('batch_units', 'batch_outcomes')]
    every = old + ['batch_units']
    ddl = [
        """create table batch_amendment(id integer primary key check(id = 1), version text not null,
            batch_id text not null, base_init_id text not null, record blob not null, record_sha256 text not null,
            created real not null)""",
        """create table batch_revocations(id integer primary key, reason text not null, at real not null)""",
        """create table batch_leases(id text primary key, max_units integer not null check(max_units between 1 and """
        + str(MAX_FINITE_UNITS) + """), opened real not null, expires real not null check(expires > opened))""",
        """create table batch_nonces(nonce text primary key, lease_id text not null references batch_leases(id),
            catalog_snapshot_sha256 text not null, demand_source_sha256 text not null, issued real not null,
            ttl integer not null check(ttl between 1 and 900))""",
        """create table batch_decisions(id integer primary key, lease_id text not null references batch_leases(id),
            server_nonce text not null unique references batch_nonces(nonce), provenance text not null,
            raw_capture blob not null, raw_sha256 text not null, decision blob not null, sku text not null,
            demand_source_id text not null, customer_explicit_qty integer, proposed_qty integer not null
            check(proposed_qty between 1 and """ + str(MAX_FINITE_UNITS) + """), recorded real not null,
            unique(lease_id, demand_source_id))""",
        """create table batch_units(id integer primary key check(id >= 1), lease_id text not null
            references batch_leases(id), decision_id integer not null references batch_decisions(id),
            unit_index integer not null check(unit_index >= 1), sku text not null, quote_id text not null unique,
            credits text not null, address text not null, chain_id integer not null, nonce text not null,
            max_gas_wei text not null, total_wei text not null check(total_wei glob '[1-9]*'
            and total_wei not glob '*[^0-9]*'), status text not null check(status in ('presign', 'signed')),
            signed_hash text unique, created real not null, signed_at real,
            unique(decision_id, unit_index), unique(address, chain_id, nonce))""",
        """create table batch_outcomes(intent_id integer primary key references batch_units(id), status text not null
            check(status in ('confirmed', 'unknown')), tx_hash text, facts blob not null, recorded real not null)""",
    ]
    ddl += [f"create trigger {t}_no_{op} before {op} on {t} begin select raise(abort, 'immutable'); end"
            for t in ('batch_amendment', 'batch_revocations', 'batch_leases', 'batch_nonces', 'batch_decisions',
                      'batch_outcomes') for op in ('update', 'delete')]
    ddl += [
        "create trigger batch_units_no_delete before delete on batch_units begin select raise(abort, 'immutable'); end",
        """create trigger batch_units_one_transition before update on batch_units when not (((old.status = 'presign'
            and new.status = 'signed' and new.address is old.address and new.chain_id is old.chain_id
            and new.nonce is old.nonce) or (old.status = 'presign' and new.status = 'presign'
            and new.signed_hash is null and new.signed_at is null
            and old.address = 'native:shop' and old.chain_id = 0 and old.nonce = 'presign:' || old.quote_id
            and exists(select 1 from batch_tx_intents i where i.unit_id = old.id and i.address = new.address
                       and i.chain_id = new.chain_id and i.nonce = new.nonce)))
            and old.signed_hash is null
            and (new.status = 'presign' or (new.signed_hash is not null and new.signed_at is not null))
            and new.id is old.id and new.lease_id is old.lease_id
            and new.decision_id is old.decision_id and new.unit_index is old.unit_index and new.sku is old.sku
            and new.quote_id is old.quote_id and new.credits is old.credits and new.max_gas_wei is old.max_gas_wei
            and new.total_wei is old.total_wei and new.created is old.created)
            begin select raise(abort, 'immutable'); end""",
        f"""create trigger batch_guard before insert on batch_units begin
            select raise(abort, 'batch: amendment missing or revoked')
                where (select count(*) from batch_amendment) != 1 or exists(select 1 from batch_revocations);
            select raise(abort, 'batch: lease missing or expired')
                where not exists(select 1 from batch_leases l where l.id = new.lease_id and new.created >= l.opened
                                 and new.created < l.expires);
            select raise(abort, 'batch: decision not bound to this lease/sku')
                where not exists(select 1 from batch_decisions d where d.id = new.decision_id
                                 and d.lease_id = new.lease_id and d.sku = new.sku);
            select raise(abort, 'batch: unit beyond MARKET AI proposed finite qty')
                where new.unit_index > (select proposed_qty from batch_decisions where id = new.decision_id);
            select raise(abort, 'batch: unit beyond explicit customer qty for this source')
                where (select customer_explicit_qty from batch_decisions where id = new.decision_id) is not null
                  and new.unit_index > (select customer_explicit_qty from batch_decisions where id = new.decision_id);
            select raise(abort, 'batch: demand source already consumed by another decision')
                where exists(select 1 from batch_units u join batch_decisions d on d.id = u.decision_id
                             where u.decision_id != new.decision_id and d.demand_source_id =
                             (select demand_source_id from batch_decisions where id = new.decision_id));
            select raise(abort, 'batch: lease max units reached')
                where (select count(*) from batch_units where lease_id = new.lease_id)
                      >= (select max_units from batch_leases where id = new.lease_id);
            select raise(abort, 'global: unresolved/UNKNOWN intent in any route') where {_unresolved(allp, voids, recons)};
            select raise(abort, 'global: quote/nonce already used by another route')
                where {' or '.join(_cross(t) for t in old)};
            select raise(abort, 'global: lifetime {cap_wei // 10**18} tOKRW all-in exceeded') where {_exceeds(every, 'new.total_wei', voids, cap_wei // _E12)};
            select raise(abort, 'global: original periodic spacing < 1800 s since last original/amend admission')
                where {' or '.join(_close(t) for t in old)};
            select raise(abort, 'batch: clock regression')
                where exists(select 1 from batch_units x where x.created > new.created);
        end""",
        """create trigger batch_outcome_matches before insert on batch_outcomes
            when new.status = 'confirmed' and not exists(select 1 from batch_units a where a.id = new.intent_id
                 and a.status = 'signed' and a.signed_hash = new.tx_hash)
            begin select raise(abort, 'outcome must match the signed batch unit'); end""",
    ]
    ddl.append(ENSURE_NATIVE_SCHEMA)                   # nt.ensure_schema(con) runs here, same migration transaction
    ddl.append(f"""create trigger batch_tx_intent_guard before insert on batch_tx_intents begin
            select raise(abort, 'global: actual nonce already used by another route')
                where {' or '.join(f"exists(select 1 from {t} x where lower(x.address) = lower(new.address) and "
                                   f"x.chain_id = new.chain_id and x.nonce = new.nonce)" for t in old)}
                   or exists(select 1 from batch_units x where x.id != new.unit_id
                             and lower(x.address) = lower(new.address) and x.chain_id = new.chain_id
                             and x.nonce = new.nonce)
                   or exists(select 1 from batch_tx_intents x where lower(x.address) = lower(new.address)
                             and x.chain_id = new.chain_id and x.nonce = new.nonce);
            select raise(abort, 'batch: actual tx total above unit reservation')
                where cast(new.total_wei as integer) > (select cast(total_wei as integer) from batch_units
                                                        where id = new.unit_id);
        end""")
    for t in old:                                      # ADDED triggers: old routes count batch liabilities
        ddl.append(f"""create trigger batch_liability_{t} before insert on {t} begin
            select raise(abort, 'global: unresolved/UNKNOWN batch unit')
                where {_unresolved([('batch_units', 'batch_outcomes')], voids, recons)};
            select raise(abort, 'global: quote/nonce already used by the batch route') where {_cross('batch_units')}
                or exists(select 1 from batch_tx_intents x where lower(x.address) = lower(new.address)
                          and x.chain_id = new.chain_id and x.nonce = new.nonce)
                or exists(select 1 from batch_units x where lower(x.address) = lower(new.address)
                          and x.chain_id = new.chain_id and x.nonce = new.nonce);
            select raise(abort, 'global: lifetime {cap_wei // 10**18} tOKRW all-in exceeded (incl. batch)')
                where {_exceeds(every, 'new.total_wei', voids, cap_wei // _E12)};
            select raise(abort, 'global: periodic spacing < 1800 s since last batch admission')
                where {_close('batch_units')};
        end""")
    return ddl


ENSURE_NATIVE_SCHEMA = None                            # sentinel in batch_ddl: call nt.ensure_schema(con)


def _tables(con):
    return {r[0] for r in con.execute("select name from sqlite_master where type in ('table', 'trigger')")}


def connect(path, timeout=2.0):
    con = sqlite3.connect(f'file:{Path(path).as_posix()}?mode=rw', uri=True, timeout=timeout, isolation_level=None)
    con.execute('pragma foreign_keys = on')
    return con


def _original_guard():
    return _load('owner_batch_original_guard', ROOT / 'recurring_trade_guard.py')


def read_anchor(marker_path):
    """The original immutable init marker (<db>.init.json written once by RecurringLedger.initialize), read-only."""
    try:
        return json.loads(Path(marker_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _money_snapshot(con, names):
    """Every original row + counters (authority, intents, outcomes, and scope-amendment rows if present)."""
    return {t: [list(r) for r in con.execute(f'select * from {t} order by rowid')]
            for t in ('authority', 'intents', 'outcomes', 'amend_intents', 'amend_outcomes') if t in names}


def install(con, init_id, record, now, *, anchor=None):
    """Additive migration in one IMMEDIATE transaction. Refuses a foreign DB/init, a DB whose original schema is not
    the exact RecurringLedger.initialize schema, a missing/foreign immutable init marker (anchor), and any record
    whose accepted is not True. nt.ensure_schema runs inside the SAME transaction. Never drops anything; proves every
    original row/counter is identical before commit. Returns the before/after proof."""
    names = _tables(con)
    if 'authority' not in names or 'intents' not in names:
        raise Halt('not the recurring_trade_100 ledger (authority/intents missing)')
    row = con.execute('select init_id from authority where id = 1').fetchone()
    if row is None or row[0] != init_id:
        raise Halt(f'init_id mismatch: db={row and row[0]} expected={init_id}')
    rg = _original_guard()
    if con.execute('select scope, init_id from authority').fetchall() != [(rg.SCOPE, init_id)]:
        raise Halt('original authority row is not the original scope/init')
    ref = sqlite3.connect(':memory:')
    try:
        ref.executescript(rg.SCHEMA)
        want = [r for r in ref.execute("select type, name, sql from sqlite_master") if not r[1].startswith('sqlite_')]
    finally:
        ref.close()
    have = set(con.execute("select type, name, sql from sqlite_master"))
    if not want or not all(x in have for x in want):
        raise Halt('original initialization schema missing or altered')
    if not (isinstance(anchor, dict) and set(anchor) == {'scope', 'init_id', 'db'} and anchor['scope'] == rg.SCOPE
            and anchor['init_id'] == init_id and anchor['db'] == Path(DB_REL).name):
        raise Halt('original immutable init anchor missing or mismatched')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('install_record_not_accepted')
    if 'batch_amendment' in names:
        raise Halt('batch amendment already installed')
    before = sorted(r for r in con.execute("select type, name, sql from sqlite_master"))
    con.execute('begin immediate')
    try:
        money_before = _money_snapshot(con, names)
        for s in batch_ddl('amend_intents' in names):
            if s is ENSURE_NATIVE_SCHEMA:
                nt.ensure_schema(con)
            else:
                con.execute(s)
        con.execute('insert into batch_amendment values (1, ?, ?, ?, ?, ?, ?)',
                    (BATCH_SCHEMA_VERSION, BATCH_ID, init_id, canon(record), sha(record), now))
        after = {(t, n, s) for t, n, s in con.execute("select type, name, sql from sqlite_master")}
        assert all(x in after for x in before), 'pre-existing schema object changed'
        assert {'batch_pay_bindings', 'batch_tx_intents'} <= {n for _, n, _ in after}, 'native schema missing'
        money_after = _money_snapshot(con, names)
        assert money_after == money_before, 'original rows/counters changed'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(original_rows_sha256_before=sha(money_before), original_rows_sha256_after=sha(money_after),
                original_counts={t: len(v) for t, v in money_before.items()}, native_schema_in_same_tx=True)


def open_lease(con, lease_id, max_units, opened, ttl_s):
    con.execute('insert into batch_leases values (?, ?, ?, ?)', (lease_id, max_units, opened, opened + ttl_s))


def issue_nonce(con, lease_id, catalog_sha, demand_sha, now, ttl=600):
    """Owner-server nonce binding a single MARKET AI decision to the lease + exact catalog/demand snapshots."""
    nonce = 'bn-' + hashlib.sha256(f'{lease_id}|{catalog_sha}|{demand_sha}|{now}|{time.perf_counter_ns()}'.encode()
                                   ).hexdigest()[:32]
    con.execute('insert into batch_nonces values (?, ?, ?, ?, ?, ?)', (nonce, lease_id, catalog_sha, demand_sha,
                                                                       now, ttl))
    return nonce


def _int(v, lo=None):
    return type(v) is int and (lo is None or v >= lo)


def decision_problem(d):
    if not isinstance(d, dict) or set(d) != DECISION_KEYS or d['schema'] != DECISION_SCHEMA:
        return 'decision_shape'
    if d['demand_kind'] in DEMAND_KINDS_REFUSED or d['demand_kind'] not in DEMAND_KINDS_OK:
        return 'not_customer_demand'
    q = d['customer_explicit_qty']
    if q is not None and not _int(q, 1):
        return 'explicit_qty_malformed'
    p = d['proposed_purchase_qty']
    if not _int(p, 1) or p > MAX_FINITE_UNITS:
        return 'proposed_qty_not_finite'
    if q is not None and p > q:
        return 'proposed_qty_exceeds_explicit_customer_qty'
    if d['proposed_purchase_qty_label'] != QTY_LABEL:
        return 'qty_label'
    c = d['customer_conditions']
    if not isinstance(c, dict) or set(c) != {'grade', 'max_credits', 'min_life_s'}:
        return 'conditions_shape'
    if c['grade'] is not None and not (isinstance(c['grade'], str) and c['grade']):
        return 'grade_malformed'
    for k in ('max_credits', 'min_life_s'):
        if c[k] is not None and not _int(c[k], 1):
            return f'{k}_malformed'
    if not _int(d['resale_credits'], 1):
        return 'resale_malformed'
    if not all(isinstance(d[k], str) and d[k] for k in ('sku', 'demand_source_id', 'server_nonce', 'lease_id')):
        return 'ids_malformed'
    return None


def record_decision(con, raw_text, now):
    """Trusted writer for the captured operatorclient->Mind response TEXT. The decision must carry a live,
    unconsumed owner nonce bound to the same lease/catalog/demand snapshot. Consumption == unique row."""
    try:
        start, end = raw_text.index('{'), raw_text.rindex('}') + 1
        d = json.loads(raw_text[start:end])
    except ValueError:
        raise Halt('decision_unparseable')
    p = decision_problem(d)
    if p:
        raise Halt(p)
    n = con.execute('select lease_id, catalog_snapshot_sha256, demand_source_sha256, issued, ttl from batch_nonces '
                    'where nonce = ?', (d['server_nonce'],)).fetchone()
    if n is None:
        raise Halt('nonce_unknown')
    if (n[0], n[1], n[2]) != (d['lease_id'], d['catalog_snapshot_sha256'], d['demand_source_sha256']):
        raise Halt('nonce_binding_mismatch')
    if not n[3] <= now < n[3] + n[4]:
        raise Halt('nonce_expired')
    try:
        cur = con.execute('insert into batch_decisions(lease_id, server_nonce, provenance, raw_capture, raw_sha256, '
                          'decision, sku, demand_source_id, customer_explicit_qty, proposed_qty, recorded) '
                          'values (?,?,?,?,?,?,?,?,?,?,?)',
                          (d['lease_id'], d['server_nonce'], DECISION_PROVENANCE, raw_text.encode(),
                           sha(raw_text.encode()), canon(d), d['sku'], d['demand_source_id'],
                           d['customer_explicit_qty'], d['proposed_purchase_qty'], now))
    except sqlite3.IntegrityError as e:
        raise Halt(f'decision_replay_or_duplicate_source: {e}')
    return cur.lastrowid


def ledger_status(con):
    """Fresh read-only all-in status across every route; UNKNOWN anywhere => unresolved."""
    names = _tables(con)
    tabs = [t for t in ('intents', 'amend_intents', 'batch_units') if t in names]
    voids = 'batch_voids' in names
    recons = 'batch_reconciles' in names
    spent = sum(int(r[0]) for t in tabs for r in con.execute(f'select total_wei from {t}{_live(t, voids)}'))
    pairs = [('intents', 'outcomes'), ('amend_intents', 'amend_outcomes'), ('batch_units', 'batch_outcomes')]
    unresolved = sum(con.execute(f"select count(*) from {i} x where not exists(select 1 from {o} y where "
                                 f"y.intent_id = x.id and y.status = 'confirmed')"
                                 + (f" and {_VOID_X}" if voids and i == 'batch_units' else '')
                                 + (f" and {_RECON_X}" if recons and i == 'batch_units' else '')).fetchone()[0]
                     for i, o in pairs if i in names)
    return dict(committed_wei=spent, remaining_wei=lifetime_cap_wei(con) - spent, unresolved=unresolved)


def _admit(con, lease_id, decision_id, idx, sku, q, max_gas_wei, now):
    """ONE immediate transaction: batch_units row + (native quotes) the frozen pay binding. Native quotes carry a
    placeholder identity; the actual (address, chain, nonce) is persisted by BatchLedger.sign before signing."""
    if not (_int(max_gas_wei, 0) and _int(q.get('total'), 1)):
        raise Halt('admission_inputs_malformed')
    total = q['total'] * CREDIT_WEI + max_gas_wei
    if 'pay' in q:            # native: server placeholder only; BatchLedger.sign binds the actual signer identity
        ident = ('native:shop', 0, f"presign:{q['qid']}")
    else:                     # explicit fixture kit only
        ident = (q['address'], q['chain_id'], str(q['nonce']))
    con.execute('begin immediate')
    try:
        cur = con.execute('insert into batch_units(lease_id, decision_id, unit_index, sku, quote_id, credits, address, '
                          'chain_id, nonce, max_gas_wei, total_wei, status, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (lease_id, decision_id, idx, sku, q['qid'], str(q['total']), *ident, str(max_gas_wei),
                           str(total), 'presign', now))
        if 'pay' in q:
            nt.bind_pay(con, cur.lastrowid, q, now)
        con.execute('commit')
        return cur.lastrowid
    except BaseException:
        con.execute('rollback')
        raise


def _gas_inputs_problem(gas_reserve_credits, max_gas_wei):
    if not (_int(gas_reserve_credits, 0) and _int(max_gas_wei, 0)):
        return 'gas_inputs_not_nonnegative_int'
    if gas_reserve_credits < -(-max_gas_wei // CREDIT_WEI):
        return 'gas_reserve_credits_below_ceil_max_gas_wei'
    return None


# ---- BUY_HOLD (owner 1575912758547845241 '1 ㄱㄱ' -> parent option 1: acquire + hold now, sale wiring in parallel)
# Trust boundary: a Python dict is NOT cryptographic authority. Only the parent verifiedOwnerScope launch code (which
# checked the fixed owner message/provenance and the accepted source manifest) may construct hold_approval; a raw
# CLI/caller mode string grants nothing. run_batch re-checks every field and the CURRENT source hashes.
SELL_READY = 'sell_ready'
HOLD_MODE = 'hold_pending_registration'
HOLD_STATE = 'held_pending_registration'
HOLD_SCHEMA_VERSION = 'owner-hold-receipts-v1'
HOLD_OWNER_MESSAGE_ID = '1575912758547845241'
HOLD_PARENT_MESSAGE_ID = '1575881874717548565'
HOLD_APPROVAL_TEXT = '1 ㄱㄱ'
HOLD_PROVENANCE = 'parent_verified_owner_scope'
HOLD_APPROVAL_KEYS = frozenset({'accepted', 'owner_message_id', 'parent_message_id', 'approval_text',
                                'clarification_option', 'acquisition_mode', 'provenance', 'decision_id',
                                'catalog_snapshot_sha256', 'source_sha256'})
HOLD_SOURCES = ('owner_batch.py', 'native_transport.py', 'gas_receipts.py')   # gas_receipts: GAS_PREFLIGHT
HOLD_KINDS = frozenset({'goods', 'food'})
CERT_SHOP = 'kimchyoungman'
KIT_SCRIPTS = ROOT.parents[2] / 'scripts/round4'


def source_sha256_now():
    return {n: hashlib.sha256((HERE / n).read_bytes()).hexdigest() for n in HOLD_SOURCES}


def catalog_sha256(snapshot):
    """Catalog binding rule. RAW (bytes/str): sha256 of the exact raw UTF-8 bytes, the same digest the decision
    snapshot/capture records for catalog_raw.json. LEGACY FIXTURE FORMAT (dict): sha256 of canon(snapshot object);
    kept only for existing canonical-dict fixtures, never claimed equal to a raw-bytes hash."""
    if isinstance(snapshot, (bytes, str)):
        return hashlib.sha256(_raw_bytes(snapshot)).hexdigest()
    return sha(snapshot)


def _raw_bytes(raw):
    return raw.encode('utf-8') if isinstance(raw, str) else bytes(raw)


def _strict_pairs(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('duplicate_key')
    return dict(pairs)


def _reject_constant(c):
    raise ValueError('nonfinite_constant:' + c)


def _finite_catalog_float(value):
    import math
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('nonfinite_number')
    return result


def strict_catalog(raw):
    """Strict decode of raw catalog bytes: utf-8, JSON without duplicate keys / NaN / Infinity, a catalog list."""
    try:
        obj = json.loads(_raw_bytes(raw).decode('utf-8'), object_pairs_hook=_strict_pairs,
                         parse_constant=_reject_constant, parse_float=_finite_catalog_float)
    except (UnicodeDecodeError, ValueError) as e:
        raise Halt(f'hold_admission:catalog_raw_malformed:{e}')
    if not isinstance(obj, dict) or not isinstance(obj.get('catalog'), list):
        raise Halt('hold_admission:catalog_snapshot_shape')
    return obj


def hold_approval_problem(a, decision_id, d):
    if not isinstance(a, dict) or set(a) != HOLD_APPROVAL_KEYS:
        return 'shape'
    want = dict(accepted=True, owner_message_id=HOLD_OWNER_MESSAGE_ID, parent_message_id=HOLD_PARENT_MESSAGE_ID,
                approval_text=HOLD_APPROVAL_TEXT, clarification_option=1, acquisition_mode=HOLD_MODE,
                provenance=HOLD_PROVENANCE)
    for k, v in want.items():
        if a[k] is not v and not (type(a[k]) is type(v) and a[k] == v):
            return f'{k}_mismatch'
    if type(a['decision_id']) is not int or a['decision_id'] != decision_id:
        return 'decision_id_mismatch'
    if a['catalog_snapshot_sha256'] != d.get('catalog_snapshot_sha256'):
        return 'catalog_snapshot_sha256_mismatch'
    if a['source_sha256'] != source_sha256_now():
        return 'source_sha256_mismatch'
    return None


def protocol_admission(snapshot, sku, decision_catalog_sha):
    """prePurchaseEligibility for hold mode (NOT sell readiness): the same fresh catalog snapshot the decision is
    bound to, the selected SKU exactly once with legal kind goods/food, and the hash-pinned native wire available."""
    if isinstance(snapshot, (bytes, bytearray, str)):
        fmt = 'raw_utf8_bytes'
        if catalog_sha256(bytes(snapshot) if isinstance(snapshot, bytearray) else snapshot) != decision_catalog_sha:
            raise Halt('hold_admission:catalog_snapshot_sha256_mismatch')       # hash BEFORE decode; never rehash
        snapshot = strict_catalog(snapshot)
    else:
        fmt = 'legacy_fixture_canonical_dict'
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get('catalog'), list):
            raise Halt('hold_admission:catalog_snapshot_shape')
        if catalog_sha256(snapshot) != decision_catalog_sha:
            raise Halt('hold_admission:catalog_snapshot_sha256_mismatch')
    hits = [x for x in snapshot['catalog'] if isinstance(x, dict) and x.get('sku') == sku]
    if len(hits) != 1:
        raise Halt(f'hold_admission:sku_occurrences:{len(hits)}')
    kind = hits[0].get('kind')
    if kind not in HOLD_KINDS:
        raise Halt(f'hold_admission:unsupported_kind:{kind!r}')
    try:
        src = nt.native_source_sha()
    except Exception as e:
        raise Halt(f'hold_admission:native_wire_unavailable:{e}')
    return dict(sku=sku, kind=kind, catalog_snapshot_sha256=decision_catalog_sha, native_source_sha256=src,
                catalog_format=fmt)


def _cert_kits():
    import sys
    if str(KIT_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(KIT_SCRIPTS))
    import maroo
    import market_kit
    return maroo, market_kit


def hold_market_address():
    """The market's cert-signing address (checkout_closure.market_address: live finance snapshot, read-only)."""
    import sys
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import checkout_closure
    try:
        return checkout_closure.market_address(ROOT)
    except Exception as e:
        raise Halt(f'hold_market_address_unavailable:{e}')


def hold_cert_problem(unit, sku, kind, market_address):
    """Authentic certificate: exact market_kit.check_accept rule maroo.verify(market, sig, canon(cert)) plus binding
    of shop/sku/unit/kind/expires_at to the quoted (or inventory) unit. Signature presence alone is never enough."""
    if not isinstance(unit, dict) or unit.get('sku') != sku:
        return 'unit_shape'
    if unit.get('kind', kind) != kind:
        return 'unit_kind'
    w = unit.get('cert')
    if not isinstance(w, dict) or not isinstance(w.get('cert'), dict) or not isinstance(w.get('sig'), str):
        return 'cert_missing'
    c = w['cert']
    if (c.get('shop'), c.get('sku'), c.get('unit'), c.get('kind')) != (CERT_SHOP, sku, unit.get('unit'), kind):
        return 'cert_binding'
    if kind == 'food' and c.get('grade') is None:
        # AUTOBUY_FOODRECON_20261202: market food certs carry grade null; the grade is derived from expires_at
        # (official market_kit.check_accept). The unit grade must still be a market grade; expiry binds below.
        if unit.get('grade') not in ('A', 'B', 'C'):
            return 'cert_grade_binding'
    elif not isinstance(c.get('grade'), str) or not c['grade'] or c['grade'] != unit.get('grade'):
        return 'cert_grade_binding'
    if 'expires_at' not in c or c['expires_at'] != unit.get('expires_at'):
        return 'cert_expiry_binding'
    maroo, mk = _cert_kits()
    try:
        ok = maroo.verify(market_address, w['sig'], mk.canon(c)) is True
    except Exception:
        ok = False
    return None if ok else 'cert_signature'


HOLD_DDL = [
    """create table batch_hold_install(id integer primary key check(id = 1), version text not null,
        record blob not null, record_sha256 text not null, created real not null)""",
    """create table batch_hold_receipts(id integer primary key, unit_id integer not null unique
        references batch_units(id), decision_id integer not null references batch_decisions(id),
        unit_index integer not null, sku text not null, quote_id text not null unique, tx_hash text not null unique,
        state text not null check(state = 'held_pending_registration'), ready integer not null check(ready = 0),
        acquisition_mode text not null check(acquisition_mode = 'hold_pending_registration'),
        facts blob not null, facts_sha256 text not null, cert blob not null, cert_sha256 text not null,
        approval blob not null, approval_sha256 text not null, catalog_snapshot_sha256 text not null,
        recorded real not null)""",
    """create trigger batch_hold_receipt_confirmed before insert on batch_hold_receipts
        when not exists(select 1 from batch_units u join batch_outcomes o on o.intent_id = u.id
                        where u.id = new.unit_id and u.status = 'signed' and o.status = 'confirmed'
                        and o.tx_hash = new.tx_hash and u.signed_hash = new.tx_hash and u.quote_id = new.quote_id
                        and u.decision_id = new.decision_id and u.sku = new.sku)
        begin select raise(abort, 'hold receipt must match a confirmed signed batch unit'); end""",
] + [f"create trigger {t}_no_{op} before {op} on {t} begin select raise(abort, 'immutable'); end"
     for t in ('batch_hold_install', 'batch_hold_receipts') for op in ('update', 'delete')]


def hold_installed(con):
    return {'batch_hold_install', 'batch_hold_receipts'} <= _tables(con)


def _batch_snapshot(con, names):
    return {t: [[v.hex() if isinstance(v, bytes) else v for v in r]
                for r in con.execute(f'select * from {t} order by rowid')]
            for t in sorted(names) if t.startswith('batch_') and t in {r[0] for r in con.execute(
                "select name from sqlite_master where type = 'table'")}}


def install_hold(con, record, now):
    """Explicit additive migration for an EXISTING batch DB (and new DBs after install()): one IMMEDIATE transaction
    that only CREATEs the hold tables/triggers. Proves every pre-existing schema object and every original + batch
    row is identical before commit. Refuses accepted != True, a missing batch amendment, or a second install."""
    names = _tables(con)
    if 'batch_amendment' not in names:
        raise Halt('batch_amendment_not_installed')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('hold_install_record_not_accepted')
    if 'batch_hold_install' in names or 'batch_hold_receipts' in names:
        raise Halt('hold_already_installed')
    before = sorted(con.execute("select type, name, sql from sqlite_master"))
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for s in HOLD_DDL:
            con.execute(s)
        con.execute('insert into batch_hold_install values (1, ?, ?, ?, ?)',
                    (HOLD_SCHEMA_VERSION, canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after == rows_before, 'original/batch rows changed'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), rows_sha256_after=sha(rows_after),
                added=sorted(n for _, n, _ in after - set(before)))


HOLD_INSTALL_KEYS = frozenset({'accepted', 'owner_message_id', 'source_sha256', 'init_id', 'lifetime_wei'})


def hold_install_record_problem(con, record):
    """The parent hold-install record must bind the fixed owner message, the immutable original init anchor id
    (also equal to the DB authority/batch_amendment rows), the finite 100-credit lifetime and current sources."""
    if not isinstance(record, dict) or set(record) != HOLD_INSTALL_KEYS or record['accepted'] is not True:
        return 'shape'
    if record['owner_message_id'] != HOLD_OWNER_MESSAGE_ID:
        return 'owner_message_id_mismatch'
    if record['init_id'] != ORIGINAL_INIT_ID:
        return 'init_id_mismatch'
    if type(record['lifetime_wei']) is not int or record['lifetime_wei'] != CAP_WEI:
        return 'lifetime_wei_mismatch'
    if record['source_sha256'] != source_sha256_now():
        return 'source_sha256_mismatch'
    names = _tables(con)
    if 'batch_amendment' not in names:
        return 'batch_amendment_not_installed'
    if con.execute('select init_id from authority').fetchall() != [(ORIGINAL_INIT_ID,)]:
        return 'db_authority_init_mismatch'
    if con.execute('select base_init_id from batch_amendment').fetchall() != [(ORIGINAL_INIT_ID,)]:
        return 'db_batch_amendment_init_mismatch'
    return None


def bind_hold_install(con, record, now):
    """Run-time binding: install the additive hold tables once under a verified record, or, when already installed,
    require the stored record to bind the same owner/init/lifetime (sources may legitimately be newer)."""
    p = hold_install_record_problem(con, record)
    if p:
        raise Halt(f'hold_install_binding:{p}')
    if not hold_installed(con):
        return dict(installed_now=True, proof=install_hold(con, record, now))
    rows = con.execute('select record from batch_hold_install').fetchall()
    try:
        stored = json.loads(rows[0][0]) if len(rows) == 1 else None
    except ValueError:
        stored = None
    if not isinstance(stored, dict) or any(stored.get(k) != record[k] for k in
                                           ('accepted', 'owner_message_id', 'init_id', 'lifetime_wei')):
        raise Halt('hold_install_binding:stored_record_mismatch')
    return dict(installed_now=False, stored_record_sha256=sha(stored))


def _record_hold(con, uid, decision_id, d, q, tx, facts, approval, idx, now):
    cert = facts['inventory_unit']['cert']
    con.execute('insert into batch_hold_receipts(unit_id, decision_id, unit_index, sku, quote_id, tx_hash, state, '
                'ready, acquisition_mode, facts, facts_sha256, cert, cert_sha256, approval, approval_sha256, '
                'catalog_snapshot_sha256, recorded) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (uid, decision_id, idx, d['sku'], q['qid'], tx, HOLD_STATE, 0, HOLD_MODE, canon(facts), sha(facts),
                 canon(cert), sha(cert), canon(approval), sha(approval), d['catalog_snapshot_sha256'], now))
    return dict(unit_index=idx, qid=q['qid'], unit=q['unit']['unit'], tx=tx, cost=q['total'], ready=False,
                state=HOLD_STATE, certificate_verified=True, facts_sha256=sha(facts))


def _gas_preflight(kit, q, max_gas_wei, receipt_dir, clock):
    """Native kits MUST expose gas_preflight (fail closed otherwise). Rejection => immutable task-local receipt
    (outside the financial ledger) and Halt BEFORE any batch unit / intent / sign / pay. Approved max_gas_wei and the
    original 100 all-in cap are unchanged; the signer guard still re-checks the actual signing-time gas."""
    f = getattr(kit, 'gas_preflight', None)
    if not callable(f):
        raise Halt('gas_preflight:unavailable')
    try:
        pf = f(q, max_gas_wei)
    except Exception:
        raise Halt('gas_preflight:error') from None
    if isinstance(pf, dict) and pf.get('ok') is False:
        code, meta = pf.get('code'), pf.get('meta')
        if not isinstance(code, str) or code not in nt.grc.REASON_CODES or not isinstance(meta, dict):
            raise Halt('gas_preflight:rejection_malformed')
        try:
            nt.grc.write('preflight_before_admission', code, root=receipt_dir, clock=clock,
                         quote_id=nt.grc.clean_qid(q.get('qid')), native_source_sha256=q.get('native_source_sha256')
                         if isinstance(q.get('native_source_sha256'), str) and len(q['native_source_sha256']) == 64
                         else None, sdk_pay_sha256=nt.PAY_ALGO_SHA256, owned_code_sha256=nt.owned_code_sha(),
                         **{k: meta[k] for k in ('estimate', 'gas', 'max_fee', 'value', 'fee_bound', 'total_wei',
                                               'max_gas_wei') if k in meta})
        except Exception:
            raise Halt(f'gas_preflight:{code}:receipt_unpersisted') from None
        raise Halt(f'gas_preflight:{code}') from None
    if not (isinstance(pf, dict) and pf.get('max_gas_wei') == max_gas_wei and type(pf.get('fee_bound')) is int
            and 0 < pf['fee_bound'] <= max_gas_wei and pf.get('total_wei') == pf.get('value', -1) + pf['fee_bound']
            and pf.get('value') == q['total'] * CREDIT_WEI):
        raise Halt('gas_preflight:result_mismatch')
    return pf


def run_batch(con, kit, decision_id, *, gas_reserve_credits, max_gas_wei, fresh_budget, readiness=None,
              clock=time.time, acquisition_mode=SELL_READY, hold_approval=None, catalog_snapshot=None,
              gas_receipt_dir=None):
    """Sequential units. Each unit: fresh budget -> checkout readiness (BEFORE pay) -> ONE authentic quote ->
    reject-only gate -> atomic admission (+pay binding) -> pay the SAME quote's pay object -> verify the signer-persisted
    signed row == returned tx -> confirm SAME quote -> actual unit facts == quote -> readiness again.
    Native kits (kit.native is True) require a snapshot-bound decision. Non-native kits only with kit.fixture is True.
    Any uncertainty halts the whole batch. Returns per-unit receipts; raises Halt with exact reason.

    acquisition_mode='hold_pending_registration' (owner 1575912758547845241, option 1): NO sell readiness callback;
    instead hold_approval + protocol_admission(catalog_snapshot) BEFORE any quote,
    the authenticated quote before admission/pay (validating a certificate if supplied), and a mandatory
    market-signed certificate + exact actual facts AFTER confirm. Every unit is recorded
    ready=false / held_pending_registration in the append-only batch_hold_receipts table."""
    if acquisition_mode not in (SELL_READY, HOLD_MODE):
        raise Halt('acquisition_mode_unknown')
    hold = acquisition_mode == HOLD_MODE
    if not hold and (hold_approval is not None or catalog_snapshot is not None):
        raise Halt('hold_inputs_without_hold_mode')
    if not hold and not callable(readiness):
        raise Halt('readiness_callback_missing')
    native = getattr(kit, 'native', False) is True
    if not native and getattr(kit, 'fixture', False) is not True:
        raise Halt('kit_not_native_and_not_explicit_fixture')
    if hold and not native:
        raise Halt('hold_requires_native_kit')
    g = _gas_inputs_problem(gas_reserve_credits, max_gas_wei)
    if g:
        raise Halt(g)
    row = con.execute('select lease_id, decision, provenance from batch_decisions where id = ?',
                      (decision_id,)).fetchone()
    if row is None:
        raise Halt('decision_missing')
    lease_id, d = row[0], json.loads(row[1])
    if native and row[2] != DECISION_PROVENANCE:
        raise Halt('native_requires_snapshot_bound_decision')
    if hold:
        if not hold_installed(con):
            raise Halt('hold_ledger_not_installed')
        p = hold_approval_problem(hold_approval, decision_id, d)
        if p:
            raise Halt(f'hold_approval:{p}')
        adm = protocol_admission(catalog_snapshot, d['sku'], d['catalog_snapshot_sha256'])
        mkt = hold_market_address()
    c = d['customer_conditions']
    dm = dict(sku=d['sku'], grade=c['grade'], max_credits=c['max_credits'], min_life_s=c['min_life_s'],
              resale_credits=d['resale_credits'])
    if con.execute('select 1 from batch_units u join batch_decisions x on x.id = u.decision_id where '
                   'x.demand_source_id = ? and u.decision_id != ?', (d['demand_source_id'], decision_id)).fetchone():
        raise Halt('demand_source_already_consumed')
    done = con.execute('select count(*) from batch_units where decision_id = ?', (decision_id,)).fetchone()[0]
    receipts = []
    sizes = lot_plan(d['proposed_purchase_qty'], native and hold)           # r13: one payment per lot
    for idx in range(done + 1, len(sizes) + 1):
        n = sizes[idx - 1]
        st = ledger_status(con)
        if st['unresolved']:
            raise Halt(f'UNKNOWN/unresolved intents: {st["unresolved"]}')
        fb = fresh_budget()
        if not (isinstance(fb, dict) and _int(fb.get('remaining_wei'), 0) and fb.get('fresh') is True):
            raise Halt('fresh_budget_unknown')
        remaining = min(fb['remaining_wei'], st['remaining_wei'])
        if not hold:
            pre = readiness(d['sku'], None)
            if pre is not True:
                raise Halt(f'checkout_prepay_readiness_missing:{pre}')
        try:
            q = kit.quote(d['sku'], n) if n > 1 else kit.quote(d['sku'])
        except Exception as e:
            raise Halt(f'quote_refused:{e}')
        members = q.get('units') if n > 1 else [q.get('unit')]
        if not (isinstance(members, list) and len(members) == n and members[0] == q.get('unit')):
            raise Halt('lot_quote_units_mismatch')
        # AUTOBUY_SUNK_20261202 (owner chat 2026-12-02 "Yes, sunk cost"): the shop's accumulated storage backlog that
        # the market charges with the next lot is a sunk shop cost, not this unit's cost. The profit gate judges the
        # unit on goods + mandatory fees (+ gas reserve + resale fee); the FULL total still binds the budget, the
        # signer reservation and the payment below. Only a verified native breakdown (goods+storage+fees == total).
        gate_total = q.get('total')
        if native and all(type(q.get(k)) is int for k in ('goods', 'storage', 'fees')) and q['storage'] >= 0                 and q['goods'] + q['storage'] + q['fees'] == q.get('total'):
            gate_total = q['total'] - q['storage']
        gate = None                                  # r13: every lot unit on its per-unit share (n == 1: unchanged)
        for m in members:
            gate = gate or qg.quote_gate(dm, m, -(-gate_total // n) if type(gate_total) is int else gate_total,
                                         q.get('qid'), q.get('deadline'), -(-gas_reserve_credits // n), now=clock())
        if gate:
            raise Halt(f'quote_gate:{gate}')
        if q['total'] * CREDIT_WEI + max_gas_wei > remaining:
            raise Halt('insufficient_remaining_budget')
        for m in members if hold else []:
            if m.get('cert') is not None:
                cp = hold_cert_problem(m, d['sku'], adm['kind'], mkt)
                if cp:
                    raise Halt(f'hold_quote_certificate:{cp}')           # before admission => zero intent/pay
        if native:                                   # GAS_PREFLIGHT: read-only, same quote, before admission
            _gas_preflight(kit, q, max_gas_wei, gas_receipt_dir, clock)
        try:
            uid = _admit(con, lease_id, decision_id, idx, d['sku'], q, max_gas_wei, clock())
        except sqlite3.IntegrityError as e:
            raise Halt(f'admission_refused:{e}')
        try:
            tx = kit.pay(q) if native else kit.pay(q['qid'])
        except Exception as e:
            raise Halt(f'pay_outcome_UNKNOWN:{type(e).__name__}')    # unit stays presign => blocks everything
        if native:
            r0 = con.execute("select u.status, u.signed_hash from batch_units u join batch_tx_intents i on "
                             "i.unit_id = u.id where u.id = ? and i.status = 'signed' and i.signed_hash = "
                             "u.signed_hash and i.address = u.address and i.chain_id = u.chain_id and "
                             "i.nonce = u.nonce", (uid,)).fetchone()
            if not (isinstance(tx, str) and r0 == ('signed', tx.lower())):
                raise Halt('pay_tx_not_the_signer_persisted_hash_UNKNOWN')
        else:                                          # explicit fixture path only (no signer in the loop)
            con.execute("update batch_units set status = 'signed', signed_hash = ?, signed_at = ? where id = ?",
                        (tx, clock(), uid))
        try:
            facts = kit.confirm(q, tx) if native else kit.confirm(q['qid'])
        except Exception as e:
            con.execute("insert into batch_outcomes values (?, 'unknown', ?, ?, ?)",
                        (uid, tx, canon({'error': type(e).__name__}), clock()))
            raise Halt(f'confirm_UNKNOWN:{type(e).__name__}')
        u = q['unit']
        actual_ok = (isinstance(facts, dict) and facts.get('qid') == q['qid'] and facts.get('unit') == u['unit']
                     and facts.get('sku') == d['sku'] and facts.get('grade') == u.get('grade')
                     and facts.get('expires_at') == u.get('expires_at') and facts.get('cost') == q['total'])
        if actual_ok and n > 1:                      # r13: the whole lot, in quote order, exactly
            invs = facts.get('inventory_units')
            actual_ok = (facts.get('lot') == {'n': n, 'units': [m['unit'] for m in members]}
                         and isinstance(invs, list) and len(invs) == n and invs[0] == facts.get('inventory_unit')
                         and all(isinstance(i, dict) and i.get('unit') == m['unit'] and i.get('sku') == d['sku']
                                 and i.get('grade') == m.get('grade') and i.get('expires_at') == m.get('expires_at')
                                 for i, m in zip(invs, members)))
        if hold and actual_ok:
            confirmed_now = clock()
            for inv, m in zip(facts.get('inventory_units') if n > 1 else [facts.get('inventory_unit')], members):
                exp = inv.get('expires_at') if isinstance(inv, dict) else None
                life_known = type(exp) in (int, float) and math.isfinite(exp)
                actual_ok = actual_ok and (isinstance(inv, dict)
                             and (m.get('cert') is None or inv.get('cert') == m['cert'])
                             and hold_cert_problem(inv, d['sku'], adm['kind'], mkt) is None
                             and (adm['kind'] != 'food' or (life_known and exp > confirmed_now))
                             and (c['min_life_s'] is None or
                                  (life_known and exp - confirmed_now >= c['min_life_s'])))
        # A hold confirmation is durable only together with its truthful held receipt. If receipt
        # persistence fails, roll back the outcome too: the signed unit remains UNKNOWN and blocks all routes.
        if hold:
            con.execute('begin immediate')
        try:
            con.execute('insert into batch_outcomes values (?, ?, ?, ?, ?)',
                        (uid, 'confirmed' if actual_ok else 'unknown', tx, canon(facts if isinstance(facts, dict)
                                                                                 else {'raw': repr(facts)}), clock()))
            if hold:
                receipt = (_record_hold(con, uid, decision_id, d, q, tx, facts, hold_approval, idx, clock())
                           if actual_ok else None)
                con.execute('commit')
        except BaseException:
            if hold and con.in_transaction:
                con.execute('rollback')
            raise
        if not actual_ok:
            raise Halt('confirmed_facts_mismatch_UNKNOWN')
        if hold:
            receipts.append(receipt)
            continue
        r = readiness(d['sku'], facts)
        receipts.append(dict(unit_index=idx, qid=q['qid'], unit=u['unit'], tx=tx, cost=q['total'], ready=r))
        if r is not True:
            raise Halt(f'price_checkout_readiness_missing:{r}')
    return receipts


def native_price_readiness(root=ROOT):
    """Existing native price producer: adaptive_price.bounds + sku_floor (read-only). Missing SKU => exact reason."""
    ap = _load('owner_batch_adaptive_price', Path(root) / 'adaptive_price.py')

    def ready(sku, facts):
        try:
            f = ap.sku_floor(ap.bounds(root), sku)
        except Exception as e:
            return f'adaptive_price_bounds_unreadable:{type(e).__name__}'
        return True if f is not None else f'no_native_price_floor_for_{sku}'
    return ready


CHECKOUT_ACTIVATION_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'   # generic_sku_checkout@6 loader
CHECKOUT_LOGIC_REL = 'tools/generic_sku_checkout/logic.py'
REGISTRY_KEYS = {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'}


def checkout_readiness(root=ROOT):
    """Exact loader paths of tools/.deprecated/generic_sku_checkout@6/logic.py (read-only, no JWT): accepted
    activation, registry entry bound to the CURRENT generic_sku_checkout logic hash, journal file present."""
    root = Path(root)

    def ready(sku, facts=None):
        try:
            a = json.loads((root / CHECKOUT_ACTIVATION_REL).read_text(encoding='utf8'))
            own = hashlib.sha256((root / CHECKOUT_LOGIC_REL).read_bytes()).hexdigest()
        except (OSError, ValueError) as e:
            return f'checkout_activation_unreadable:{type(e).__name__}'
        if not isinstance(a, dict) or a.get('accepted') is not True or not isinstance(a.get('checkout_registry'), dict):
            return 'checkout_activation_not_accepted'
        r = a['checkout_registry'].get(sku)
        if not isinstance(r, dict) or set(r) != REGISTRY_KEYS or r['tool'] != 'generic_sku_checkout' \
                or r['logic_sha256'] != own or not _int(r['price_credits'], 1) or r['kind'] not in ('goods', 'food'):
            return f'no_checkout_registry_for_{sku}'
        if not (root / 'demand_checkout_records' / f'{sku}.json').is_file():
            return f'no_checkout_journal_for_{sku}'
        return True
    return ready


def combined_readiness(root=ROOT):
    price, chk = native_price_readiness(root), checkout_readiness(root)

    def ready(sku, facts=None):
        p = price(sku, facts)
        return chk(sku, facts) if p is True else p
    return ready


def checkout_producer_proposal(con, decision_id, root=ROOT):
    """Producer for the AI-selected SKU/resale price: the exact registry entry the @6 loader requires. Price is the
    recorded Market-AI resale_credits (no engineering price policy). NOT applied: the parent must merge it into
    CHECKOUT_ACTIVATION_REL and create the journal via the existing checkout flow."""
    d = json.loads(con.execute('select decision from batch_decisions where id = ?', (decision_id,)).fetchone()[0])
    own = hashlib.sha256((Path(root) / CHECKOUT_LOGIC_REL).read_bytes()).hexdigest()
    jid = 'ob-' + hashlib.sha256(f'{BATCH_ID}|{decision_id}|{d["sku"]}'.encode()).hexdigest()[:32]
    return {'sku': d['sku'], 'entry': dict(tool='generic_sku_checkout', logic_sha256=own,
                                          price_credits=d['resale_credits'], journal_id=jid, kind='goods'),
            'journal_path': f'demand_checkout_records/{d["sku"]}.json', 'applied': False,
            'missing': 'parent must merge entry into ' + CHECKOUT_ACTIVATION_REL + ' (accepted:true) and create the '
                       'journal with the existing checkout flow; kind=goods is an assumption to confirm'}


# ---- AUTOBUY_RESUME_20261202 (owner chat 2026-12-02 "Yes, resolve it" / "Yes, build it") -------------------------
# Append-only void of a batch unit that provably never reached signing: still presign with the native placeholder
# identity, no batch_tx_intents row, no outcome, and the caller-supplied chain readback shows the shop wallet's
# latest == pending nonce == (highest nonce the ledger knows signed for that wallet) + 1. Nothing is deleted or
# updated; a voided unit can never be signed, confirmed or updated afterwards.
VOID_SCHEMA_VERSION = 'batch-void-v1'
VOID_REASON = 'presign_never_signed_chain_verified'
VOID_EVIDENCE_KEYS = frozenset({'chain_id', 'shop_address', 'rpc_latest_nonce', 'rpc_pending_nonce', 'observed_at',
                                'quote_id', 'rpc_url', 'note'})
VOID_DDL = [
    """create table batch_void_install(id integer primary key check(id = 1), version text not null,
        record blob not null, record_sha256 text not null, created real not null)""",
    f"""create table batch_voids(unit_id integer primary key references batch_units(id), reason text not null
        check(reason = '{VOID_REASON}'), evidence blob not null, evidence_sha256 text not null, recorded real not null)""",
    """create trigger batch_void_guard before insert on batch_voids
        when not exists(select 1 from batch_units u where u.id = new.unit_id and u.status = 'presign'
                        and u.signed_hash is null and u.signed_at is null and u.address = 'native:shop'
                        and u.chain_id = 0 and u.nonce = 'presign:' || u.quote_id)
          or exists(select 1 from batch_tx_intents i where i.unit_id = new.unit_id)
          or exists(select 1 from batch_outcomes o where o.intent_id = new.unit_id)
        begin select raise(abort, 'void: unit reached signing or has an outcome'); end""",
    """create trigger batch_void_blocks_tx_intent before insert on batch_tx_intents
        when exists(select 1 from batch_voids v where v.unit_id = new.unit_id)
        begin select raise(abort, 'void: voided unit can never be signed'); end""",
    """create trigger batch_void_blocks_outcome before insert on batch_outcomes
        when exists(select 1 from batch_voids v where v.unit_id = new.intent_id)
        begin select raise(abort, 'void: voided unit can never get an outcome'); end""",
    """create trigger batch_void_blocks_unit_update before update on batch_units
        when exists(select 1 from batch_voids v where v.unit_id = old.id)
        begin select raise(abort, 'void: voided unit is immutable'); end""",
] + [f"create trigger {t}_no_{op} before {op} on {t} begin select raise(abort, 'immutable'); end"
     for t in ('batch_void_install', 'batch_voids') for op in ('update', 'delete')]


def _trigger_stmts(ddl):
    import re
    out = {}
    for x in ddl:
        m = isinstance(x, str) and re.match(r'\s*create trigger (\w+)', x)
        if m:
            out[m.group(1)] = x
    return out


def install_voids(con, record, now):
    """Additive migration: creates the void tables/triggers and REPLACES only the batch_guard / batch_liability_*
    trigger text with the void-aware text from batch_ddl(..., voids=True), after proving the live text is exactly
    batch_ddl(..., voids=False). One IMMEDIATE transaction; every other schema object and every row is unchanged."""
    names = _tables(con)
    if 'batch_amendment' not in names or 'batch_tx_intents' not in names:
        raise Halt('batch_amendment_not_installed')
    if 'batch_voids' in names or 'batch_void_install' in names:
        raise Halt('voids_already_installed')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('void_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old, new = _trigger_stmts(batch_ddl(has_amend)), _trigger_stmts(batch_ddl(has_amend, voids=True))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('void_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:   # sqlite uppercases the keyword
            raise Halt(f'void_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in VOID_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_void_install values (1, ?, ?, ?, ?)',
                    (VOID_SCHEMA_VERSION, canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after == rows_before, 'original/batch rows changed'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), rows_sha256_after=sha(rows_after), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


def _known_signed_nonces(con, address):
    out = []
    names = _tables(con)
    for t in ('intents', 'amend_intents', 'batch_tx_intents'):
        if t in names:
            out += [int(r[0]) for r in con.execute(f"select nonce from {t} where lower(address) = lower(?) "
                                                  f"and status = 'signed'", (address,))]
    return out


def void_unit(con, unit_id, evidence, now):
    """Insert ONE void row. evidence carries the live chain readback for the shop wallet; the code (not the caller)
    derives the expected next nonce from the ledger's own signed rows. Returns the stored evidence sha256."""
    if 'batch_voids' not in _tables(con):
        raise Halt('voids_not_installed')
    if not isinstance(evidence, dict) or set(evidence) != VOID_EVIDENCE_KEYS:
        raise Halt('void_evidence_shape')
    row = con.execute('select quote_id from batch_units where id = ?', (unit_id,)).fetchone()
    if row is None or evidence['quote_id'] != row[0]:
        raise Halt('void_unit_or_quote_mismatch')
    known = _known_signed_nonces(con, evidence['shop_address'])
    if not known:
        raise Halt('void_no_known_signed_nonce_for_wallet')
    expected = max(known) + 1
    if not (type(evidence['rpc_latest_nonce']) is int
            and evidence['rpc_latest_nonce'] == evidence['rpc_pending_nonce'] == expected):
        raise Halt(f'void_chain_nonce_not_explained:{evidence["rpc_latest_nonce"]}/{evidence["rpc_pending_nonce"]}'
                   f'!={expected}')
    con.execute('begin immediate')
    try:
        con.execute('insert into batch_voids values (?, ?, ?, ?, ?)',
                    (unit_id, VOID_REASON, canon(evidence), sha(evidence), now))
        con.execute('commit')
    except sqlite3.IntegrityError as e:
        con.execute('rollback')
        raise Halt(f'void_refused:{e}')
    except BaseException:
        if con.in_transaction:
            con.execute('rollback')
        raise
    return sha(evidence)


# ---- AUTOBUY_FOODRECON_20261202: evidence-bound reconciliation of a false-UNKNOWN signed unit
RECON_SCHEMA_VERSION = 'batch-reconcile-v1'
RECON_REASON = 'signed_chain_success_unit_in_inventory_local_fact_rule'
RECON_EVIDENCE_KEYS = frozenset({'chain_id', 'shop_address', 'tx_hash', 'receipt_status', 'block_number', 'tx_nonce',
                                 'tx_from', 'tx_value_wei', 'inventory_unit', 'inventory_sku', 'observed_at', 'rpc_url',
                                 'cause', 'note'})
RECON_DDL = [
    """create table batch_recon_install(id integer primary key check(id = 1), version text not null,
        record blob not null, record_sha256 text not null, created real not null)""",
    f"""create table batch_reconciles(unit_id integer primary key references batch_units(id), reason text not null
        check(reason = '{RECON_REASON}'), evidence blob not null, evidence_sha256 text not null, recorded real not null)""",
    """create trigger batch_reconcile_guard before insert on batch_reconciles
        when not exists(select 1 from batch_units u join batch_tx_intents i on i.unit_id = u.id
                        join batch_outcomes o on o.intent_id = u.id
                        where u.id = new.unit_id and u.status = 'signed' and u.signed_hash is not null
                        and i.status = 'signed' and i.signed_hash = u.signed_hash and o.status = 'unknown'
                        and o.tx_hash = u.signed_hash)
          or exists(select 1 from batch_hold_receipts h where h.unit_id = new.unit_id)
        begin select raise(abort, 'reconcile: only a signed unit with an unknown outcome on its own tx'); end""",
] + [f"create trigger {t}_no_{op} before {op} on {t} begin select raise(abort, 'immutable'); end"
     for t in ('batch_recon_install', 'batch_reconciles') for op in ('update', 'delete')]


def install_reconciles(con, record, now):
    """Additive migration (same shape as install_voids): creates the reconcile tables/triggers and REPLACES only the
    batch_guard / batch_liability_* trigger text with batch_ddl(..., voids=True, recons=True), after proving the live
    text is exactly batch_ddl(..., voids=True). One IMMEDIATE transaction; every other object and every row unchanged."""
    names = _tables(con)
    if 'batch_voids' not in names or 'batch_hold_receipts' not in names:
        raise Halt('voids_or_hold_not_installed')
    if 'batch_reconciles' in names or 'batch_recon_install' in names:
        raise Halt('reconciles_already_installed')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('recon_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('recon_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'recon_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in RECON_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_recon_install values (1, ?, ?, ?, ?)',
                    (RECON_SCHEMA_VERSION, canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert {k: v for k, v in rows_after[1].items() if k not in ('batch_recon_install', 'batch_reconciles')} \
            == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


CAP_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v1'
CAP_DDL = [
    """create table batch_cap_install(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)""",
] + [f"create trigger batch_cap_install_no_{op} before {op} on batch_cap_install begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def _cap_text_ok(con, names, cap_wei):
    want = _trigger_stmts(batch_ddl('amend_intents' in names, voids='batch_voids' in names,
                                    recons='batch_reconciles' in names, cap_wei=cap_wei))
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    names_ = [n for n in want if n == 'batch_guard' or n.startswith('batch_liability_')]
    return bool(names_) and all(live.get(n) == 'CREATE TRIGGER' + want[n].strip()[len('create trigger'):] for n in names_)


def lifetime_cap_wei(con):
    """r12: effective all-in cap. LIFETIME_WEI only when the immutable cap row records exactly CAP_WEI -> LIFETIME_WEI
    AND every live guard trigger carries exactly the LIFETIME_WEI text; otherwise the ORIGINAL CAP_WEI (never wider
    than what the DB guard enforces)."""
    names = _tables(con)
    if 'batch_cap_install' not in names:
        return CAP_WEI
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        return CAP_WEI
    if 'batch_cap_install2' in names:                                    # r26
        if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI))]:
            return CAP_WEI
        if 'batch_cap_install3' in names:                                # r32
            if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME3_WEI))]:
                return CAP_WEI
            if 'batch_cap_install4' in names:                            # r33
                if con.execute('select from_wei, to_wei from batch_cap_install4').fetchall() != [(str(LIFETIME3_WEI), str(LIFETIME4_WEI))]:
                    return CAP_WEI
                if 'batch_cap_install5' in names:                        # r46
                    if con.execute('select from_wei, to_wei from batch_cap_install5').fetchall() != [(str(LIFETIME4_WEI), str(LIFETIME_WEI))]:
                        return CAP_WEI
                    return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
                return LIFETIME4_WEI if _cap_text_ok(con, names, LIFETIME4_WEI) else CAP_WEI
            return LIFETIME3_WEI if _cap_text_ok(con, names, LIFETIME3_WEI) else CAP_WEI
        return LIFETIME2_WEI if _cap_text_ok(con, names, LIFETIME2_WEI) else CAP_WEI
    return LIFETIME_PREV_WEI if _cap_text_ok(con, names, LIFETIME_PREV_WEI) else CAP_WEI


def install_cap(con, record, now):
    """r12 owner-approved cap raise (same shape as install_reconciles): creates batch_cap_install and REPLACES only the
    batch_guard / batch_liability_* trigger text CAP_WEI -> LIFETIME_WEI, after proving the live text is exactly the
    CAP_WEI text. One IMMEDIATE transaction; every other schema object and every row unchanged."""
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if 'batch_cap_install' in names:
        raise Halt('cap_already_installed')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_PREV_WEI))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('cap_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'cap_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in CAP_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP_SCHEMA_VERSION, str(CAP_WEI), str(LIFETIME_PREV_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_PREV_WEI, 'cap not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


CAP2_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v2'
CAP2_DDL = [
    """create table batch_cap_install2(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)""",
] + [f"create trigger batch_cap_install2_no_{op} before {op} on batch_cap_install2 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap2(con, record, now):
    """r26 owner-approved second raise PREV -> LIFETIME (owner chat 2026-12-03 "예산 300으로 올려줘"). Requires the r12
    row == (CAP, PREV) and the live guard text == PREV; swaps ONLY batch_guard / batch_liability_* text to LIFETIME and
    inserts the immutable batch_cap_install2 row, in one IMMEDIATE transaction; every other object and row unchanged."""
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if 'batch_cap_install' not in names:
        raise Halt('cap1_not_installed')
    if 'batch_cap_install2' in names:
        raise Halt('cap2_already_installed')
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        raise Halt('cap1_row_unexpected')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_PREV_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME2_WEI))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('cap_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'cap_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in CAP2_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install2 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP2_SCHEMA_VERSION, str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME2_WEI, 'cap2 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


CAP3_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v3'
CAP3_DDL = [
    """create table batch_cap_install3(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)""",
] + [f"create trigger batch_cap_install3_no_{op} before {op} on batch_cap_install3 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap3(con, record, now):
    """r32 owner-approved third raise LIFETIME2 -> LIFETIME (owner chat 2026-12-06 "500까지 하자"). Requires rows 1-2 ==
    (CAP, PREV), (PREV, LIFETIME2) and the live guard text == LIFETIME2; swaps ONLY batch_guard / batch_liability_* text to
    LIFETIME and inserts the immutable batch_cap_install3 row, in one IMMEDIATE transaction; every other object and row
    unchanged."""
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if 'batch_cap_install' not in names or 'batch_cap_install2' not in names:
        raise Halt('cap1_or_cap2_not_installed')
    if 'batch_cap_install3' in names:
        raise Halt('cap3_already_installed')
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        raise Halt('cap1_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI))]:
        raise Halt('cap2_row_unexpected')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME2_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME3_WEI))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('cap_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'cap_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in CAP3_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install3 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP3_SCHEMA_VERSION, str(LIFETIME2_WEI), str(LIFETIME3_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME3_WEI, 'cap3 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


CAP4_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v4'
CAP4_DDL = [
    """create table batch_cap_install4(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)""",
] + [f"create trigger batch_cap_install4_no_{op} before {op} on batch_cap_install4 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap4(con, record, now):
    """r33 owner-approved fourth raise LIFETIME3 -> LIFETIME (owner chat 2026-12-06 "예산 1000까지 올려"). Requires rows 1-3
    == (CAP, PREV), (PREV, LIFETIME2), (LIFETIME2, LIFETIME3) and the live guard text == LIFETIME3; swaps ONLY batch_guard /
    batch_liability_* text to LIFETIME and inserts the immutable batch_cap_install4 row, in one IMMEDIATE transaction; every
    other object and row unchanged."""
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if not all(t in names for t in ('batch_cap_install', 'batch_cap_install2', 'batch_cap_install3')):
        raise Halt('cap1_2_3_not_installed')
    if 'batch_cap_install4' in names:
        raise Halt('cap4_already_installed')
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        raise Halt('cap1_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI))]:
        raise Halt('cap2_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME3_WEI))]:
        raise Halt('cap3_row_unexpected')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME3_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME4_WEI))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('cap_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'cap_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in CAP4_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install4 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP4_SCHEMA_VERSION, str(LIFETIME3_WEI), str(LIFETIME4_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME4_WEI, 'cap4 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


CAP5_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v5'
CAP5_DDL = [
    """create table batch_cap_install5(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)""",
] + [f"create trigger batch_cap_install5_no_{op} before {op} on batch_cap_install5 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap5(con, record, now):
    """r46 owner-approved fifth raise LIFETIME4 -> LIFETIME (owner chat 2026-12-08 "한도 올려" -> "2,000 tOKRW"). Requires
    rows 1-4 == (CAP, PREV), (PREV, LIFETIME2), (LIFETIME2, LIFETIME3), (LIFETIME3, LIFETIME4) and the live guard text ==
    LIFETIME4; swaps ONLY batch_guard / batch_liability_* text to LIFETIME and inserts the immutable batch_cap_install5 row,
    in one IMMEDIATE transaction; every other object and row unchanged."""
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if not all(t in names for t in ('batch_cap_install', 'batch_cap_install2', 'batch_cap_install3', 'batch_cap_install4')):
        raise Halt('cap1_2_3_4_not_installed')
    if 'batch_cap_install5' in names:
        raise Halt('cap5_already_installed')
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        raise Halt('cap1_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI))]:
        raise Halt('cap2_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME3_WEI))]:
        raise Halt('cap3_row_unexpected')
    if con.execute('select from_wei, to_wei from batch_cap_install4').fetchall() != [(str(LIFETIME3_WEI), str(LIFETIME4_WEI))]:
        raise Halt('cap4_row_unexpected')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME4_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_WEI))
    swap = sorted(n for n in old if old[n] != new[n])
    if not swap or any(not (n == 'batch_guard' or n.startswith('batch_liability_')) for n in swap):
        raise Halt('cap_trigger_swap_set_unexpected')
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    for n in swap:
        if live.get(n) != 'CREATE TRIGGER' + old[n].strip()[len('create trigger'):]:
            raise Halt(f'cap_trigger_text_drift:{n}')
    before = {r for r in con.execute("select type, name, sql from sqlite_master") if r[1] not in swap}
    con.execute('begin immediate')
    try:
        rows_before = (_money_snapshot(con, names), _batch_snapshot(con, names))
        for n in swap:
            con.execute(f'drop trigger {n}')
        for x in CAP5_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install5 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP5_SCHEMA_VERSION, str(LIFETIME4_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_WEI, 'cap5 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


def reconcile_unit(con, unit_id, evidence, now):
    """Insert ONE reconcile row. The code (not the caller) checks the evidence against the unit's own signed rows:
    tx hash, sender, nonce, value == quoted credits, chain receipt SUCCESS, and the quoted unit id in shop inventory."""
    if 'batch_reconciles' not in _tables(con):
        raise Halt('reconciles_not_installed')
    if not isinstance(evidence, dict) or set(evidence) != RECON_EVIDENCE_KEYS:
        raise Halt('recon_evidence_shape')
    row = con.execute("select u.signed_hash, u.credits, u.sku, i.address, i.chain_id, i.nonce, i.value, o.facts "
                      "from batch_units u join batch_tx_intents i on i.unit_id = u.id and i.status = 'signed' "
                      "join batch_outcomes o on o.intent_id = u.id and o.status = 'unknown' where u.id = ?",
                      (unit_id,)).fetchone()
    if row is None:
        raise Halt('recon_unit_not_signed_unknown')
    signed, credits, sku, addr, cid, nonce, value, facts = row
    try:
        facts = json.loads(facts)
    except (TypeError, ValueError):
        raise Halt('recon_facts_unparseable')
    ok = (evidence['tx_hash'] == signed and evidence['receipt_status'] == 1 and type(evidence['block_number']) is int
          and evidence['tx_from'].lower() == addr.lower() == evidence['shop_address'].lower()
          and evidence['chain_id'] == cid and str(evidence['tx_nonce']) == str(nonce)
          and str(evidence['tx_value_wei']) == str(value) == str(int(credits) * CREDIT_WEI)
          and evidence['inventory_sku'] == sku == facts.get('sku') and evidence['inventory_unit'] == facts.get('unit'))
    if not ok:
        raise Halt('recon_evidence_mismatch')
    con.execute('begin immediate')
    try:
        con.execute('insert into batch_reconciles values (?, ?, ?, ?, ?)',
                    (unit_id, RECON_REASON, canon(evidence), sha(evidence), now))
        con.execute('commit')
    except sqlite3.IntegrityError as e:
        con.execute('rollback')
        raise Halt(f'recon_refused:{e}')
    except BaseException:
        if con.in_transaction:
            con.execute('rollback')
        raise
    return sha(evidence)
