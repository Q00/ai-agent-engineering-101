"""Scope amendment 1 (owner message 1575830041672032368) for recurring-procurement-100-v1, SAME authority.

Versioned adapter next to the byte-identical recurring_trade_guard (sha256 51ed97fb...931f). It reuses the SAME SQLite
file <root>/.kit/recurring_trade_100_v1.sqlite3, the SAME immutable authority row/init_id/marker, all existing intents,
outcomes and signed nonces. Nothing is reset or re-initialized and no budget is added.

Parent-only migration (one transaction, refuses unless the original authority is provisioned and intact) APPENDS:
  scope_amendment     exactly one immutable record (owner approval bytes + sha, bound to the base init_id)
  amend_revocations   append-only; any row revokes every new-route admission (old route unaffected)
  snapshots           append-only official catalog / owned demand snapshots (raw bytes + sha + provenance)
  amend_intents/amend_outcomes   new-route intents, same immutability contract as intents/outcomes
  triggers            GLOBAL invariants enforced by SQLite itself on BOTH tables, so the unmodified original guard
                      (which only reads `intents`) can never admit past them:
                        lifetime all-in 100 tOKRW over intents + amend_intents (exact decimal arithmetic),
                        any unresolved intent in either table blocks every admission in both,
                        one admission per 30-minute review slot across both, nonce + quote never reused across both,
                        ELAPSED review spacing: new.created >= max(created over both tables) + 1800 s (a later UTC
                        slot alone is NOT enough: 1799 -> 1801 crosses a slot in 2 s) and no clock regression.
  market_decisions    append-only market-AI decision records (exact catalog+demand snapshot ids/shas, obs, SKU,
                      conditions, resale, review event) that every new-route preintent must bind to; each used once.
A separate anchor file <db>.amend1.json binds amendment_id, base init_id and the record sha.

Immutable-scope read conflict (explained, corrected): authority.scope still lists the 3 original SKUs and is never
changed. The original guard keeps enforcing exactly that scope on its own route. The amendment does NOT widen that row;
it is a separate record read only by this adapter. Readers that treat authority.scope + `intents` as the whole
commitment (rg.RecurringLedger.snapshot, runtime status `remaining`) would overstate remaining money after a new-route
admission: use global_snapshot() here; the DB triggers make the original admission fail closed regardless
(sqlite IntegrityError inside rg._admit -> GuardUnavailable 'could not persist the intent; nothing signed').

Per-admission SKU authorization (never a caller SKU grant): the preintent's SKU must be an exact `sku` of a catalog
snapshot written by the trusted writer, AND bound to market-AI-chosen observation ids present in an owned demand
snapshot. Trusted snapshot binding, honestly: the market does not sign its catalog. A snapshot counts as OFFICIAL only
when this module's own fetcher wrote it (pinned https URL, raw bytes + sha persisted immutably). Any other writer
(test fixtures, parent-supplied dicts) is recorded with provenance 'fixture' and the production signer refuses it.
This is a process-trust boundary (whoever can write the DB file can lie), not a cryptographic market attestation.
The original 3 SKUs never route here (they keep the original route). Engineering here is reject-only: no SKU choice,
no price, no demand interpretation.

Market decision binding (a valid catalog SKU + any current observation is NOT a grant): the preintent must name a
market_decisions row whose content equals the preintent's SKU, snapshot ids/shas, cited obs and conditions exactly.
Only provenance OFFICIAL_DECISION is production evidence, and its writer (record_official_decision) is an INERT seam that
always fails closed: the official market-AI consumer's server-owned invocation context is not integrated yet (PENDING,
see NEXT_OWNED_INTEGRATION_BRIEF.md). A caller dict, caller 'official' flag or caller-written row never authorizes;
record_fixture_decision writes provenance 'fixture', which only test ledgers accept.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import os
import re
import sqlite3
import time
import urllib.request

import recurring_trade_guard as rg
from gas_budget_guard import GuardRejected, GuardUnavailable, normalize

AMENDMENT_ID = 'scope-amendment-1575830041672032368'
AMENDMENT_SCHEMA = 'owner-scope-amendment-v1'
MIGRATION_APPROVAL_SCHEMA = 'scope-amendment-migration-approval-v1'
NEW_TOOL = 'scope_restock_100a'
PREINTENT_DIR = 'scope_amendment_records'
PREINTENT_SCHEMA = 'scope-amendment-preintent-v1'
PREINTENT_KEYS = frozenset({'schema', 'amendment_id', 'mandate_id', 'cycle_id', 'sku', 'cycle_seq', 'units',
                            'quote_id', 'credits', 'wei', 'to', 'data', 'quote_requested_at', 'quote_expires_at',
                            'prior_settlement', 'catalog_snapshot_id', 'catalog_snapshot_sha256', 'demand_snapshot_id',
                            'demand_snapshot_sha256', 'demand_obs', 'conditions', 'market_decision_id',
                            'market_decision_sha256'})
CONDITION_KEYS = frozenset({'grade', 'max_credits', 'min_life_s'})
MARKET = 'https://market.ourolabs.ai'
CATALOG_URL = MARKET + '/api/catalog'
OFFICIAL_CATALOG = 'official-http:' + CATALOG_URL
OWNED_DEMAND = 'owned-collector:demand_facts.collect'
FIXTURE = 'fixture'
OFFICIAL_DECISION = 'official-market-ai:' + NEW_TOOL          # writer not integrated: nothing can produce it today
PRODUCTION_PROVENANCE = frozenset({OFFICIAL_CATALOG, OWNED_DEMAND, OFFICIAL_DECISION})
KIND_PROVENANCE = {'catalog': OFFICIAL_CATALOG, 'demand': OWNED_DEMAND, 'decision': OFFICIAL_DECISION}
DECISION_SCHEMA = 'scope-amendment-market-decision-v1'
DECISION_KEYS = frozenset({'schema', 'amendment_id', 'review_event', 'catalog_snapshot_id', 'catalog_snapshot_sha256',
                           'demand_snapshot_id', 'demand_snapshot_sha256', 'obs', 'sku', 'conditions',
                           'resale_credits'})
SNAPSHOT_MAX_AGE = rg.REVIEW_SECONDS                  # catalog/demand snapshot must be from this review window
DEMAND_MAX_AGE = 86400                                # == demand_facts.STALE_S
ANCHOR_SUFFIX = '.amend1.json'
OBS_RE = re.compile(r'[A-Za-z0-9_:.\-]{1,128}')

COLUMNS = ('id', 'cycle_id', 'sku', 'cycle_seq', 'quote_id', 'review_slot', 'prior_settlement', 'preintent_sha256',
           'catalog_snapshot_id', 'demand_snapshot_id', 'demand_obs', 'market_decision_id', 'credits', 'address', 'chain_id', 'nonce',
           'to_addr', 'value', 'gas', 'fee_kind', 'max_fee', 'priority_fee', 'data_hex', 'total_wei', 'preimage',
           'preimage_sha256', 'tool_sha256', 'status', 'signed_hash', 'created', 'signed_at')
_FROZEN = [c for c in COLUMNS if c not in ('status', 'signed_hash', 'signed_at')]
_TABLES = ('scope_amendment', 'amend_revocations', 'snapshots', 'market_decisions', 'amend_intents', 'amend_outcomes')

# ---- exact decimal wei arithmetic inside SQLite (int64 overflows at 9.2e18 < 1e20 cap): split at 10**12
_E12 = 10**12
CAP_HI = rg.CAP_WEI // _E12
assert rg.CAP_WEI % _E12 == 0


def _hi(x):
    return f"(case when length({x}) > 12 then cast(substr({x}, 1, length({x}) - 12) as integer) else 0 end)"


def _lo(x):
    return f"cast(substr({x}, -12) as integer)"


def _exceeds(new):
    h = (f"((select coalesce(sum({_hi('total_wei')}), 0) from intents) + "
         f"(select coalesce(sum({_hi('total_wei')}), 0) from amend_intents) + {_hi(new)})")
    lo = (f"((select coalesce(sum({_lo('total_wei')}), 0) from intents) + "
          f"(select coalesce(sum({_lo('total_wei')}), 0) from amend_intents) + {_lo(new)})")
    return f"({h} + {lo} / {_E12} > {CAP_HI} or ({h} + {lo} / {_E12} = {CAP_HI} and {lo} % {_E12} > 0))"


_UNRESOLVED = ("(exists(select 1 from intents i where not exists(select 1 from outcomes o where o.intent_id = i.id)) "
               "or exists(select 1 from amend_intents a where not exists(select 1 from amend_outcomes o "
               "where o.intent_id = a.id)))")


def _cross(other, new='new'):
    return (f"exists(select 1 from {other} x where x.review_slot = {new}.review_slot or x.quote_id = {new}.quote_id "
            f"or (x.address = {new}.address and x.chain_id = {new}.chain_id and x.nonce = {new}.nonce))")


def _too_close(new='new'):
    """Elapsed spacing over BOTH tables' actual created timestamps (also rejects any clock regression)."""
    return ' or '.join(f"exists(select 1 from {t} x where x.created > {new}.created - {rg.REVIEW_SECONDS})"
                       for t in ('intents', 'amend_intents'))


DDL = [
    """create table scope_amendment(id integer primary key check(id = 1), amendment_id text not null,
        base_init_id text not null, base_scope text not null, record blob not null, record_sha256 text not null,
        approval blob not null, approval_sha256 text not null, pre_snapshot_sha256 text not null, created real not null)""",
    """create table amend_revocations(id integer primary key, reason text not null check(length(reason) > 0),
        at real not null)""",
    """create table snapshots(id integer primary key check(id >= 1), kind text not null check(kind in
        ('catalog', 'demand')), source text not null, provenance text not null, fetched_at real not null,
        raw blob not null, sha256 text not null, recorded real not null)""",
    """create table market_decisions(id integer primary key check(id >= 1), provenance text not null,
        decision blob not null, sha256 text not null, sku text not null, decided_at real not null,
        recorded real not null)""",
    """create table amend_intents(id integer primary key check(id >= 1), cycle_id text not null unique,
        sku text not null, cycle_seq integer not null check(cycle_seq >= 1), quote_id text not null unique,
        review_slot integer not null unique, prior_settlement text, preintent_sha256 text not null unique,
        catalog_snapshot_id integer not null references snapshots(id),
        demand_snapshot_id integer not null references snapshots(id), demand_obs text not null,
        market_decision_id integer not null unique references market_decisions(id),
        credits text not null, address text not null, chain_id integer not null, nonce text not null,
        to_addr text not null, value text not null, gas text not null, fee_kind text not null, max_fee text not null,
        priority_fee text not null, data_hex text not null,
        total_wei text not null check(total_wei glob '[1-9]*' and total_wei not glob '*[^0-9]*'),
        preimage text not null, preimage_sha256 text not null, tool_sha256 text not null,
        status text not null check(status in ('presign', 'signed')), signed_hash text unique, created real not null,
        signed_at real, unique(sku, cycle_seq), unique(address, chain_id, nonce))""",
    """create table amend_outcomes(intent_id integer primary key references amend_intents(id), status text not null
        check(status = 'confirmed'), tx_hash text not null, recorded real not null)""",
] + [f"create trigger {t}_no_{op} before {op} on {t} begin select raise(abort, 'immutable'); end"
     for t in ('scope_amendment', 'amend_revocations', 'snapshots', 'market_decisions', 'amend_outcomes') for op in ('update', 'delete')] + [
    "create trigger amend_intents_no_delete before delete on amend_intents begin select raise(abort, 'immutable'); end",
    """create trigger amend_intents_one_transition before update on amend_intents
        when not (old.status = 'presign' and new.status = 'signed' and old.signed_hash is null
                  and new.signed_hash is not null and new.signed_at is not null and """ +
    ' and '.join(f'new.{c} is old.{c}' for c in _FROZEN) + """)
        begin select raise(abort, 'immutable'); end""",
    # global invariants, enforced for the UNMODIFIED original guard's inserts too
    f"""create trigger global_guard_intents before insert on intents begin
        select raise(abort, 'global: unresolved intent in either route') where {_UNRESOLVED};
        select raise(abort, 'global: review slot/quote/nonce already used by the amendment route')
            where {_cross('amend_intents')};
        select raise(abort, 'global: lifetime 100 tOKRW all-in exceeded') where {_exceeds('new.total_wei')};
        select raise(abort, 'global: review spacing < 1800 s since the last admission (either route) or clock regression')
            where {_too_close()};
    end""",
    f"""create trigger global_guard_amend before insert on amend_intents begin
        select raise(abort, 'global: amendment missing or revoked')
            where (select count(*) from scope_amendment) != 1 or exists(select 1 from amend_revocations);
        select raise(abort, 'global: unresolved intent in either route') where {_UNRESOLVED};
        select raise(abort, 'global: review slot/quote/nonce already used by the original route')
            where {_cross('intents')};
        select raise(abort, 'global: lifetime 100 tOKRW all-in exceeded') where {_exceeds('new.total_wei')};
        select raise(abort, 'global: review spacing < 1800 s since the last admission (either route) or clock regression')
            where {_too_close()};
    end""",
    # PENDING: no official market-AI decision writer is integrated, so even a direct DB writer cannot plant an
    # 'official' decision. A future parent-accepted migration must replace this with the owned consumer's binding.
    f"""create trigger market_decisions_official_pending before insert on market_decisions
        when new.provenance != '{FIXTURE}'
        begin select raise(abort, 'official market-AI decision writer not integrated (PENDING)'); end""",
    """create trigger amend_outcome_signed before insert on amend_outcomes
        when not exists(select 1 from amend_intents a where a.id = new.intent_id and a.status = 'signed'
                        and a.signed_hash = new.tx_hash)
        begin select raise(abort, 'outcome must match the signed amend intent'); end""",
]


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def base_snapshot(con):
    """Canonical view of the ORIGINAL tables (same algorithm as capture_baseline.py)."""
    con.row_factory = sqlite3.Row
    try:
        snap = {t: [dict(r) for r in con.execute('SELECT * FROM ' + t)] for t in ('authority', 'intents', 'outcomes')}
    finally:
        con.row_factory = None
    spent = sum(int(r['total_wei']) for r in snap['intents'])
    return dict(sha256=_sha(json.dumps(snap, sort_keys=True, separators=(',', ':')).encode()),
                authority=snap['authority'], intents=len(snap['intents']), outcomes=len(snap['outcomes']),
                spent_wei=str(spent), remaining_wei=str(rg.CAP_WEI - spent))


def _tables(con):
    return {r[0] for r in con.execute("select name from sqlite_master where type = 'table'")}


def amendment_problem(record):
    """Owner amendment record contract (reject-only). Empty/partial/new-budget records are refused."""
    if not isinstance(record, dict) or record.get('schema') != AMENDMENT_SCHEMA:
        return 'amendment_schema'
    if record.get('approved_by_message') != AMENDMENT_ID.rsplit('-', 1)[1]:
        return 'amendment_message'
    if not (isinstance(record.get('scope'), str) and record['scope'].strip()) \
            or not (isinstance(record.get('approved_text'), str) and record['approved_text'].strip()):
        return 'amendment_empty'
    if record.get('lifetime_cap_tokrw') != 100 or type(record.get('lifetime_cap_tokrw')) is not int \
            or record.get('new_budget') is not False or record.get('reset_authority') is not False \
            or record.get('existing_spend_and_commitments_preserved') is not True \
            or record.get('unknown_payment_halts_new_admissions') is not True \
            or record.get('no_expected_loss') is not True:
        return 'amendment_terms'
    return None


def approval_problem(approval, record_sha, init_id):
    if not isinstance(approval, dict) or approval.get('schema') != MIGRATION_APPROVAL_SCHEMA:
        return 'approval_schema'
    if approval.get('accepted') is not True or approval.get('execution_accepted') is not True:
        return 'approval_not_accepted'
    if approval.get('amendment_id') != AMENDMENT_ID or approval.get('amendment_record_sha256') != record_sha \
            or approval.get('base_init_id') != init_id or approval.get('db_name') != rg.DB_NAME \
            or approval.get('new_budget') is not False or approval.get('reset') is not False:
        return 'approval_binding'
    return None


class AmendmentLedger:
    """Adapter over the SAME authority file. Never creates, repairs or re-provisions the original authority."""

    def __init__(self, root, expect_init_id, expect_record_sha256=None, clock=time.time,
                 accepted_provenance=PRODUCTION_PROVENANCE, lock_timeout=rg.LOCK_TIMEOUT):
        self.root, self.clock = Path(root).resolve(), clock
        self.base = rg.RecurringLedger(root, lock_timeout=lock_timeout, expect_init_id=expect_init_id, clock=clock)
        self.expect_init_id, self.expect_record_sha256 = expect_init_id, expect_record_sha256
        self.accepted = frozenset(accepted_provenance)
        self.anchor = self.base.path.with_name(rg.DB_NAME + ANCHOR_SUFFIX)

    # ---------------------------------------------------------------- parent-only migration
    def migrate(self, record_bytes, approval_bytes):
        """PARENT-ONLY, exactly once. Original authority must exist, match its marker and the expected init_id."""
        if not isinstance(self.expect_init_id, str):
            raise GuardRejected('migration needs the activated base init_id')
        if self.anchor.exists():
            raise GuardRejected('amendment anchor already exists; never re-migrate')
        try:
            record = json.loads(record_bytes.decode('utf-8'))
            approval = json.loads(approval_bytes.decode('utf-8'))
        except (ValueError, AttributeError):
            raise GuardRejected('amendment/approval unreadable') from None
        why = amendment_problem(record) or approval_problem(approval, _sha(record_bytes), self.expect_init_id)
        if why:
            raise GuardRejected('migration refused: ' + why)
        con = self.base.connect()          # GuardUnavailable if missing; GuardRejected if marker/authority foreign
        try:
            try:
                if con.execute('pragma integrity_check').fetchone()[0] != 'ok':
                    raise GuardRejected('original authority DB corrupt; hold')
                con.execute('begin immediate')
                try:
                    if _tables(con) & set(_TABLES):
                        raise GuardRejected('amendment tables already exist; never re-migrate')
                    pre = base_snapshot(con)
                    if pre['authority'] != [dict(id=1, scope=rg.SCOPE, init_id=self.expect_init_id,
                                                 created=pre['authority'][0]['created'])]:
                        raise GuardRejected('authority row is not the activated original')
                    for stmt in DDL:
                        con.execute(stmt)
                    con.execute('insert into scope_amendment values (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                                (AMENDMENT_ID, self.expect_init_id, rg.SCOPE, record_bytes, _sha(record_bytes),
                                 approval_bytes, _sha(approval_bytes), pre['sha256'], time.time()))
                    post = base_snapshot(con)
                    if post != pre:
                        raise GuardRejected('migration changed original rows; rolled back')
                    con.execute('commit')
                except BaseException:
                    if con.in_transaction:
                        con.execute('rollback')
                    raise
            except sqlite3.DatabaseError:
                raise GuardRejected('original authority DB unreadable/corrupt; nothing migrated') from None
        finally:
            con.close()
        with open(self.anchor, 'x', encoding='utf-8') as f:
            json.dump(dict(amendment_id=AMENDMENT_ID, base_init_id=self.expect_init_id, db=rg.DB_NAME,
                           record_sha256=_sha(record_bytes)), f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        return dict(pre=pre, post=post, record_sha256=_sha(record_bytes))

    def revoke(self, reason):
        """PARENT-ONLY append-only revocation of the whole new route (old route unaffected)."""
        con = self.connect()
        try:
            con.execute('begin immediate')
            con.execute('insert into amend_revocations(reason, at) values (?, ?)', (reason, time.time()))
            con.execute('commit')
        finally:
            con.close()

    # ---------------------------------------------------------------- connection
    def connect(self):
        try:
            a = json.loads(self.anchor.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise GuardRejected('scope amendment not migrated (anchor missing); hold') from None
        con = self.base.connect()
        try:
            if _tables(con) & set(_TABLES) != set(_TABLES):
                raise GuardRejected('scope amendment tables missing; hold')
            row = con.execute('select amendment_id, base_init_id, base_scope, record, record_sha256 '
                              'from scope_amendment').fetchall()
            if len(row) != 1:
                raise GuardRejected('scope amendment record missing (empty); hold')
            aid, init, scope, rec, rsha = row[0]
            init_now = self.base.init_id()
            if (aid, init, scope) != (AMENDMENT_ID, init_now, rg.SCOPE) or _sha(rec) != rsha \
                    or a != dict(amendment_id=aid, base_init_id=init, db=rg.DB_NAME, record_sha256=rsha) \
                    or (self.expect_record_sha256 is not None and rsha != self.expect_record_sha256) \
                    or amendment_problem(json.loads(rec.decode('utf-8'))):
                raise GuardRejected('scope amendment record/anchor not the approved one; hold')
        except sqlite3.Error:
            con.close()
            raise GuardRejected('scope amendment unreadable; hold') from None
        except BaseException:
            con.close()
            raise
        return con

    # ---------------------------------------------------------------- trusted snapshot writer / reader
    def record_snapshot(self, kind, fetch=None):
        """Trusted writer. fetch=None => this module's own pinned fetcher (official provenance).
        Any caller-supplied fetch (incl. parent dictionaries) is recorded as provenance 'fixture'."""
        if kind == 'catalog':
            source, prov = CATALOG_URL, OFFICIAL_CATALOG
            raw = official_catalog_get() if fetch is None else fetch()
        elif kind == 'demand':
            source, prov = 'demand_facts.collect', OWNED_DEMAND
            raw = owned_demand_collect(self.root) if fetch is None else fetch()
        else:
            raise GuardRejected('unknown snapshot kind')
        if fetch is not None:
            prov = FIXTURE
        if not isinstance(raw, bytes):
            raw = canon(raw)
        now = self.clock()
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                sid = con.execute('insert into snapshots(kind, source, provenance, fetched_at, raw, sha256, recorded) '
                                  'values (?, ?, ?, ?, ?, ?, ?)', (kind, source, prov, now, raw, _sha(raw),
                                                                   time.time())).lastrowid
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()
        return dict(id=sid, sha256=_sha(raw), provenance=prov, kind=kind)

    def _read_snapshot(self, con, sid, sha, kind, now):
        if type(sid) is not int or not isinstance(sha, str):
            raise GuardRejected(f'{kind} snapshot reference malformed')
        row = con.execute('select kind, provenance, fetched_at, raw, sha256 from snapshots where id = ?',
                          (sid,)).fetchone()
        if row is None or row[0] != kind:
            raise GuardRejected(f'{kind} snapshot {sid} not recorded by the trusted writer')
        if row[4] != sha or _sha(row[3]) != sha:
            raise GuardRejected(f'{kind} snapshot {sid} tampered / sha mismatch')
        if row[1] not in self.accepted or row[1] not in (KIND_PROVENANCE[kind], FIXTURE):
            raise GuardRejected(f'{kind} snapshot provenance {row[1]!r} is not official evidence')
        if not 0 <= now - row[2] <= SNAPSHOT_MAX_AGE:
            raise GuardRejected(f'{kind} snapshot is stale or from the future')
        try:
            return json.loads(row[3].decode('utf-8'))
        except ValueError:
            raise GuardRejected(f'{kind} snapshot unparseable') from None

    # ---------------------------------------------------------------- market-AI decision binding
    def record_official_decision(self, decision, invocation=None):
        """INERT trusted-consumer seam. The official market-AI decision must come from the owned runtime's
        server-owned invocation context (not a caller value). That producer is not integrated in this stage, so this
        ALWAYS fails closed and writes nothing, whatever `invocation` claims (e.g. {'official': True})."""
        raise GuardUnavailable('official market-AI decision writer not integrated (PENDING owned runtime '
                               'integration); nothing recorded')

    def record_fixture_decision(self, decision):
        """Test-only writer: provenance 'fixture' (refused by production ledgers). Content is validated against the
        referenced snapshots exactly as at admission."""
        return self._record_decision(decision, FIXTURE)

    def _record_decision(self, decision, prov):
        why = _decision_problem(decision)
        if why:
            raise GuardRejected('market decision ' + why)
        raw = canon(decision)
        now = self.clock()
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                self._decision_facts(con, decision, now, prov)
                did = con.execute('insert into market_decisions(provenance, decision, sha256, sku, decided_at, '
                                  'recorded) values (?, ?, ?, ?, ?, ?)',
                                  (prov, raw, _sha(raw), decision['sku'], now, time.time())).lastrowid
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()
        return dict(id=did, sha256=_sha(raw), provenance=prov)

    def _decision_facts(self, con, d, now, writer_prov=None):
        """Decision content vs the immutable snapshots it names (sku exactly once in catalog, obs present+current).
        A writer of provenance P may only cite snapshots of the same trust level (fixture decision -> fixture snaps)."""
        saved = self.accepted
        if writer_prov is not None:
            self.accepted = frozenset({FIXTURE}) if writer_prov == FIXTURE else frozenset(PRODUCTION_PROVENANCE)
        try:
            catalog = self._read_snapshot(con, d['catalog_snapshot_id'], d['catalog_snapshot_sha256'], 'catalog', now)
            demand = self._read_snapshot(con, d['demand_snapshot_id'], d['demand_snapshot_sha256'], 'demand', now)
        finally:
            self.accepted = saved
        if not isinstance(catalog, list) or sum(1 for x in catalog if isinstance(x, dict)
                                                and x.get('sku') == d['sku']) != 1:
            raise GuardRejected(f"{d['sku']!r} is not exactly one SKU of the official catalog snapshot")
        obs = {o.get('ref'): o for o in (demand.get('observations') if isinstance(demand, dict) else None) or []
               if isinstance(o, dict)}
        for ref in d['obs']:
            o = obs.get(ref)
            if o is None:
                raise GuardRejected(f'demand observation {ref!r} not in the owned demand snapshot')
            at = o.get('at')
            if type(at) not in (int, float) or not 0 <= now - at <= DEMAND_MAX_AGE:
                raise GuardRejected(f'demand observation {ref!r} is not current')
        return catalog, demand

    def _read_decision(self, con, did, sha, now):
        if type(did) is not int or not isinstance(sha, str):
            raise GuardRejected('market decision binding missing; no market-AI decision selected this purchase')
        row = con.execute('select provenance, decision, sha256, decided_at from market_decisions where id = ?',
                          (did,)).fetchone()
        if row is None:
            raise GuardRejected(f'market decision {did} not recorded by the trusted writer')
        if row[2] != sha or _sha(row[1]) != sha:
            raise GuardRejected(f'market decision {did} tampered / sha mismatch')
        if row[0] not in self.accepted or row[0] not in (OFFICIAL_DECISION, FIXTURE):
            raise GuardRejected(f'market decision provenance {row[0]!r} is not an official market-AI decision')
        if not 0 <= now - row[3] <= SNAPSHOT_MAX_AGE:
            raise GuardRejected('market decision is stale or from the future')
        d = json.loads(row[1].decode('utf-8'))
        why = _decision_problem(d)
        if why:
            raise GuardRejected('market decision ' + why)
        return d

    def read_decision(self, did, sha, now=None):
        """Read-only (precheck): the bound decision plus its catalog/demand snapshots, all re-verified."""
        now = self.clock() if now is None else now
        con = self.connect()
        try:
            d = self._read_decision(con, did, sha, now)
            catalog, demand = self._decision_facts(con, d, now)
            used = con.execute('select 1 from amend_intents where market_decision_id = ?', (did,)).fetchone()
        finally:
            con.close()
        if used:
            raise GuardRejected('market decision already used by an admission')
        return d, catalog, demand

    def global_snapshot(self):
        con = self.connect()
        try:
            rows = [('original',) + r for r in con.execute(
                'select i.id, i.cycle_id, i.sku, i.total_wei, i.status, o.status, i.review_slot, i.created from intents i '
                'left join outcomes o on o.intent_id = i.id order by i.id')] + \
                   [('amendment',) + r for r in con.execute(
                       'select a.id, a.cycle_id, a.sku, a.total_wei, a.status, o.status, a.review_slot, a.created '
                       'from amend_intents a '
                       'left join amend_outcomes o on o.intent_id = a.id order by a.id')]
            revoked = con.execute('select count(*) from amend_revocations').fetchone()[0] > 0
        finally:
            con.close()
        spent = sum(int(r[4]) for r in rows)
        return dict(intents=[dict(route=r[0], id=r[1], cycle_id=r[2], sku=r[3], total_wei=r[4], status=r[5],
                                  outcome=r[6] or 'UNKNOWN', review_slot=r[7], created=r[8]) for r in rows],
                    last_created=max((r[8] for r in rows), default=None),
                    spent_wei=spent, remaining_wei=rg.CAP_WEI - spent, revoked=revoked,
                    unresolved=[(r[0], r[1]) for r in rows if r[6] != 'confirmed'])

    # ---------------------------------------------------------------- admission
    def _admit(self, con, t, address, tool_sha, unit_settled):
        con.execute('begin immediate')
        try:
            if con.execute('select scope from authority').fetchall() != [(rg.SCOPE,)]:
                raise GuardRejected('persisted recurring authority does not match this runtime')
            if con.execute('select count(*) from amend_revocations').fetchone()[0]:
                raise GuardRejected('scope amendment revoked; new route closed')
            old = con.execute('select i.id, i.review_slot, i.quote_id, i.total_wei, o.status, i.created '
                              'from intents i '
                              'left join outcomes o on o.intent_id = i.id').fetchall()
            rows = con.execute('select a.id, a.cycle_id, a.sku, a.cycle_seq, a.quote_id, a.total_wei, '
                               'a.preintent_sha256, a.review_slot, o.status, a.created, a.market_decision_id '
                               'from amend_intents a '
                               'left join amend_outcomes o on o.intent_id = a.id order by a.id').fetchall()
            files = read_preintents(self.root)
            for r in rows:
                if r[1] not in files:
                    raise GuardRejected(f'admitted amendment intent {r[1]} is missing; hold')
                if files[r[1]].sha256 != r[6]:
                    raise GuardRejected(f'amendment intent {r[1]} changed after admission; hold')
            if any(r[4] != 'confirmed' for r in old) or any(r[8] != 'confirmed' for r in rows):
                raise GuardRejected('an earlier intent (either route) has no confirmed outcome (UNKNOWN); hold')
            admitted = {r[1] for r in rows}
            pending = [p for c, p in files.items() if c not in admitted]
            if len(pending) != 1:
                raise GuardRejected(f'need exactly one pending amendment intent, found {len(pending)}')
            p = pending[0]
            now = self.clock()
            if p.quote_expires_at > p.quote_requested_at + rg.QUOTE_TTL or p.quote_requested_at > now:
                raise GuardRejected('quote deadline beyond request start + 120 s')
            if p.quote_expires_at <= now:
                raise GuardRejected('quote expired; obtain a fresh quote')
            if p.to.lower() != t.to.lower() or p.wei != t.value or p.data != t.data:
                raise GuardRejected('transaction does not match the amendment intent record')
            catalog = self._read_snapshot(con, p.catalog_snapshot_id, p.catalog_snapshot_sha256, 'catalog', now)
            if not isinstance(catalog, list) or sum(1 for x in catalog if isinstance(x, dict)
                                                    and x.get('sku') == p.sku) != 1:
                raise GuardRejected(f'{p.sku!r} is not exactly one SKU of the official catalog snapshot')
            demand = self._read_snapshot(con, p.demand_snapshot_id, p.demand_snapshot_sha256, 'demand', now)
            obs = {o.get('ref'): o for o in (demand.get('observations') if isinstance(demand, dict) else None) or []
                   if isinstance(o, dict)}
            for ref in p.demand_obs:
                o = obs.get(ref)
                if o is None:
                    raise GuardRejected(f'demand observation {ref!r} not in the owned demand snapshot')
                at = o.get('at')
                if type(at) not in (int, float) or not 0 <= now - at <= DEMAND_MAX_AGE:
                    raise GuardRejected(f'demand observation {ref!r} is not current')
            dm = self._read_decision(con, p.market_decision_id, p.market_decision_sha256, now)
            bound = dict(sku=p.sku, catalog_snapshot_id=p.catalog_snapshot_id,
                         catalog_snapshot_sha256=p.catalog_snapshot_sha256, demand_snapshot_id=p.demand_snapshot_id,
                         demand_snapshot_sha256=p.demand_snapshot_sha256, obs=list(p.demand_obs),
                         conditions=p.conditions)
            diff = sorted(k for k, v in bound.items() if dm[k] != v)
            if diff:
                raise GuardRejected(f'preintent does not match the market-AI decision {p.market_decision_id} {diff}')
            if any(r[10] == p.market_decision_id for r in rows):
                raise GuardRejected('market decision already used by an admission')
            same = sorted((r for r in rows if r[2] == p.sku), key=lambda r: r[3])
            if p.cycle_seq != len(same) + 1:
                raise GuardRejected(f'cycle_seq {p.cycle_seq} for {p.sku} must be {len(same) + 1}')
            if same and (unit_settled is None or unit_settled(p.sku, same[-1][1], p.prior_settlement) is not True):
                raise GuardRejected(f'prior unit of {p.sku} ({same[-1][1]}) not proven settled; no rebuy')
            slot = int(now // rg.REVIEW_SECONDS)
            if any(r[1] == slot for r in old) or any(r[7] == slot for r in rows):
                raise GuardRejected('one purchase per review window already admitted (either route)')
            last = max([r[5] for r in old] + [r[9] for r in rows], default=None)
            if last is not None and now < last:
                raise GuardRejected('clock regression: now is before the last admission (either route); hold')
            if last is not None and now - last < rg.REVIEW_SECONDS:
                raise GuardRejected(f'review spacing {now - last:.0f} s < {rg.REVIEW_SECONDS} s since the last '
                                    'admission (either route)')
            if any(r[2] == p.quote_id for r in old) or any(r[4] == p.quote_id for r in rows):
                raise GuardRejected('quote already used')
            for tbl in ('intents', 'amend_intents'):
                if con.execute(f'select 1 from {tbl} where address = ? and chain_id = ? and nonce = ?',
                               (address, t.chain_id, str(t.nonce))).fetchone():
                    raise GuardRejected('nonce already used by this authority (replay)')
            spent = sum(int(r[3]) for r in old) + sum(int(r[5]) for r in rows)
            if spent + t.total_wei > rg.CAP_WEI:
                raise GuardRejected(f'all-in {t.total_wei} wei exceeds global remaining {rg.CAP_WEI - spent} wei')
            cur = con.execute(f"insert into amend_intents ({','.join(COLUMNS)}) values "
                              f"({','.join('?' * len(COLUMNS))})",
                              (len(rows) + 1, p.cycle_id, p.sku, p.cycle_seq, p.quote_id, slot, p.prior_settlement,
                               p.sha256, p.catalog_snapshot_id, p.demand_snapshot_id,
                               json.dumps(list(p.demand_obs)), p.market_decision_id, str(p.credits), address, t.chain_id, str(t.nonce),
                               t.to.lower(), str(t.value), str(t.gas), t.fee_kind, str(t.max_fee),
                               str(t.priority_fee), '0x' + t.data.hex(), str(t.total_wei), t.preimage(),
                               t.preimage_sha256(), tool_sha, 'presign', None, now, None))
            con.execute('commit')
            return cur.lastrowid
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def _record_signed(self, con, intent_id, signed_hash):
        con.execute('begin immediate')
        try:
            n = con.execute("update amend_intents set status = 'signed', signed_hash = ?, signed_at = ? "
                            "where id = ? and status = 'presign'", (signed_hash, time.time(), intent_id)).rowcount
            if n != 1:
                raise sqlite3.IntegrityError('intent not in presign state')
            con.execute('commit')
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def record_confirmed(self, intent_id, tx_hash):
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                row = con.execute('select a.status, a.signed_hash, o.status from amend_intents a left join '
                                  'amend_outcomes o on o.intent_id = a.id where a.id = ?', (intent_id,)).fetchone()
                if row is None or row[0] != 'signed' or row[2] is not None or not isinstance(tx_hash, str) \
                        or row[1] != tx_hash.lower():
                    raise GuardRejected('confirmation receipt does not match the signed, unresolved intent')
                con.execute("insert into amend_outcomes values (?, 'confirmed', ?, ?)",
                            (intent_id, row[1], time.time()))
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()

    def reconcile_confirmed(self, intent_id, receipt):
        """PARENT-ONLY reconciliation of an UNKNOWN amendment intent from an actual successful chain receipt."""
        if not isinstance(receipt, dict) or receipt.get('status') != '0x1' \
                or not isinstance(receipt.get('transactionHash'), str):
            raise GuardRejected('receipt is not a successful receipt; stays UNKNOWN')
        self.record_confirmed(intent_id, receipt['transactionHash'])

    def sign(self, account, tx, expect, tool_sha, unit_settled, admitted):
        t = normalize(tx, rg.CAP_WEI)
        to, wei, data = expect
        if to.lower() != t.to.lower() or wei != t.value or data != t.data:
            raise GuardRejected('transaction does not match the kit.pay request')
        try:
            con = self.connect()
        except sqlite3.Error:
            raise GuardUnavailable('recurring ledger unavailable; nothing signed') from None
        try:
            try:
                admitted.append(self._admit(con, t, account.address, tool_sha, unit_settled))
            except sqlite3.Error as e:
                raise GuardUnavailable(f'amendment guard could not persist the intent ({e}); nothing signed') \
                    from None
            signed = account.sign_transaction(t.to_sign())
            raw = bytes(signed.raw_transaction)
            signed_hash = '0x' + rg.keccak(raw).hex()
            if bytes(signed.hash) != rg.keccak(raw) or rg.Account.recover_transaction(raw) != account.address:
                raise GuardUnavailable('signed transaction does not match the signer; do not broadcast')
            try:
                self._record_signed(con, admitted[-1], signed_hash)
            except Exception:
                raise GuardUnavailable('signed hash not persisted; do not broadcast') from None
            return signed
        finally:
            con.close()


# ---------------------------------------------------------------- preintent contract
@dataclass(frozen=True)
class AmendIntent:
    cycle_id: str
    sku: str
    cycle_seq: int
    quote_id: str
    credits: int
    wei: int
    to: str
    data: bytes
    quote_requested_at: int
    quote_expires_at: int
    prior_settlement: object
    catalog_snapshot_id: int
    catalog_snapshot_sha256: str
    demand_snapshot_id: int
    demand_snapshot_sha256: str
    demand_obs: tuple
    conditions: dict
    market_decision_id: object
    market_decision_sha256: object
    sha256: str


def conditions_problem(c):
    """Omitted customer conditions stay null (never fabricated); present ones must be well formed."""
    if not isinstance(c, dict) or frozenset(c) != CONDITION_KEYS:
        return 'conditions_schema'
    g, mc, ml = c['grade'], c['max_credits'], c['min_life_s']
    if (g is not None and not (isinstance(g, str) and 0 < len(g) <= 4)) \
            or (mc is not None and not (type(mc) is int and mc > 0)) \
            or (ml is not None and not (type(ml) is int and ml >= 0)):
        return 'conditions_malformed'
    return None


def _decision_problem(d):
    """Shape of a market-AI decision record (content only; provenance/binding are checked by the ledger)."""
    if not isinstance(d, dict) or frozenset(d) != DECISION_KEYS or d['schema'] != DECISION_SCHEMA \
            or d['amendment_id'] != AMENDMENT_ID:
        return 'schema'
    if not (isinstance(d['review_event'], str) and OBS_RE.fullmatch(d['review_event'])):
        return 'review_event_malformed'
    if any(type(d[k]) is not int or d[k] < 1 for k in ('catalog_snapshot_id', 'demand_snapshot_id')) \
            or not all(isinstance(d[k], str) and rg.SHA.fullmatch(d[k])
                       for k in ('catalog_snapshot_sha256', 'demand_snapshot_sha256')):
        return 'snapshot_binding_malformed'
    o = d['obs']
    if not isinstance(o, list) or not o or len(o) > 8 or len(set(o)) != len(o) \
            or not all(isinstance(x, str) and OBS_RE.fullmatch(x) for x in o):
        return 'obs_malformed'
    if not isinstance(d['sku'], str) or not rg.SKU_RE.fullmatch(d['sku']) or d['sku'] in rg.ELIGIBLE_SKUS:
        return 'sku_not_amendment_route'
    if type(d['resale_credits']) is not int or d['resale_credits'] <= 0:
        return 'resale_required'
    return conditions_problem(d['conditions'])


def _parse(path, raw):
    try:
        x = json.loads(raw.decode('utf-8'))
    except ValueError:
        raise GuardRejected(f'unreadable amendment intent {path.name}; nothing signed') from None
    if not isinstance(x, dict) or x.get('schema') != PREINTENT_SCHEMA or x.get('mandate_id') != rg.MANDATE_ID \
            or x.get('amendment_id') != AMENDMENT_ID:
        raise GuardRejected(f'amendment intent {path.name} is not of this amendment')
    if frozenset(x) != PREINTENT_KEYS:
        raise GuardRejected(f'amendment intent {path.name} fields are not exactly the contract')
    sku, cid, qid, to, data = x['sku'], x['cycle_id'], x['quote_id'], x['to'], x['data']
    seq = rg._strict_int(x['cycle_seq'], 'cycle_seq', 1)
    if not isinstance(sku, str) or not rg.SKU_RE.fullmatch(sku):
        raise GuardRejected('amendment SKU malformed')
    if sku in rg.ELIGIBLE_SKUS:
        raise GuardRejected(f'{sku} belongs to the original route; not admitted through the amendment')
    if cid != f'{sku}.c{seq}' or path.name != f'amend_intent_{cid}.json':
        raise GuardRejected('cycle_id must equal <sku>.c<cycle_seq> and name its file')
    if x['units'] != 1 or type(x['units']) is not int:
        raise GuardRejected('a purchase must be exactly one unit')
    if not isinstance(qid, str) or not qid or len(qid) > 200 or not isinstance(to, str) \
            or not rg.ADDRESS.fullmatch(to) or not isinstance(data, str) or not rg.HEXDATA.fullmatch(data):
        raise GuardRejected('amendment intent fields malformed')
    prior = x['prior_settlement']
    if (seq == 1) != (prior is None) or (prior is not None and (not isinstance(prior, str) or not prior
                                                               or len(prior) > 200)):
        raise GuardRejected('prior_settlement must be null for cycle 1 and a reference for later cycles')
    credits = rg._strict_int(x['credits'], 'credits', 1)
    wei_s = x['wei']
    if not isinstance(wei_s, str) or not re.fullmatch(r'[1-9][0-9]*', wei_s) or credits * rg.CREDIT_WEI != int(wei_s):
        raise GuardRejected('intent credits x credit_wei != wei')
    req = rg._strict_int(x['quote_requested_at'], 'quote_requested_at', 1)
    exp = rg._strict_int(x['quote_expires_at'], 'quote_expires_at', 1)
    obs = x['demand_obs']
    if not isinstance(obs, list) or not obs or len(obs) > 8 or len(set(obs)) != len(obs) \
            or not all(isinstance(o, str) and OBS_RE.fullmatch(o) for o in obs):
        raise GuardRejected('demand_obs must be 1..8 distinct source observation ids')
    for k in ('catalog_snapshot_id', 'demand_snapshot_id'):
        rg._strict_int(x[k], k, 1)
    for k in ('catalog_snapshot_sha256', 'demand_snapshot_sha256'):
        if not isinstance(x[k], str) or not rg.SHA.fullmatch(x[k]):
            raise GuardRejected(f'{k} malformed')
    why = conditions_problem(x['conditions'])
    if why:
        raise GuardRejected(why)
    mid, msha = x['market_decision_id'], x['market_decision_sha256']   # null => refused at admission (no decision)
    if (mid is None) != (msha is None) or (mid is not None and (type(mid) is not int or mid < 1 or
                                                                 not isinstance(msha, str) or not rg.SHA.fullmatch(msha))):
        raise GuardRejected('market decision binding malformed')
    return AmendIntent(cid, sku, seq, qid, credits, int(wei_s), to, bytes.fromhex(data[2:]), req, exp, prior,
                       x['catalog_snapshot_id'], x['catalog_snapshot_sha256'], x['demand_snapshot_id'],
                       x['demand_snapshot_sha256'], tuple(obs), dict(x['conditions']), mid, msha, _sha(raw))


def read_preintents(root):
    d = Path(root).resolve() / PREINTENT_DIR
    out = {}
    for path in sorted(d.glob('amend_intent_*.json')) if d.is_dir() else ():
        try:
            raw = path.read_bytes()
        except OSError:
            raise GuardRejected(f'unreadable amendment intent {path.name}; nothing signed') from None
        p = _parse(path, raw)
        out[p.cycle_id] = p
    return out


# ---------------------------------------------------------------- official fetchers (never called by tests)
def official_catalog_get(timeout=30):
    with urllib.request.urlopen(urllib.request.Request(CATALOG_URL, headers={'Cache-Control': 'no-cache'}),
                                timeout=timeout) as r:
        if r.status != 200:
            raise GuardUnavailable('official catalog unavailable')
        return r.read()


def owned_demand_collect(root):
    import demand_facts
    return canon(demand_facts.collect(root))


# ---------------------------------------------------------------- signer route
def amendment_signer(recurring, official, approved_tool_sha256, init_id, record_sha256, unit_settled,
                     clock=time.time, accepted_provenance=PRODUCTION_PROVENANCE):
    """Extend an rg.recurring_signer (or conditional) class with the NEW_TOOL route on the same authority.
    All other tools (including safe_restock_100 / demand_quote_guard_100) are delegated unchanged."""
    approved = frozenset(approved_tool_sha256 or ())
    if not getattr(recurring, 'recurring_guard', False) or not isinstance(init_id, str) \
            or not re.fullmatch(r'[0-9a-f]{32}', init_id) or not approved \
            or not all(isinstance(h, str) and rg.SHA.fullmatch(h) for h in approved) \
            or not (isinstance(record_sha256, str) and rg.SHA.fullmatch(record_sha256)) \
            or (unit_settled is not None and not callable(unit_settled)) or not accepted_provenance:
        raise GuardRejected('amendment signer needs the recurring signer and exact sha256/init/record pins')

    class Signer(recurring):
        scope_amendment_guard = True

        def __init__(self, keys, root):
            super().__init__(keys, root)
            self.amendment_ledger = AmendmentLedger(root, init_id, record_sha256, clock, accepted_provenance)

        def do(self, req):
            c = self.caps.get(req.get('cap'))
            if c is None or c.get('tool') != NEW_TOOL or req.get('op') != 'pay':
                return super().do(req)
            if time.time() > c['until']:
                raise PermissionError('no wallet capability for this call')
            if req.get('role') != rg.ROLE:
                raise GuardRejected('amendment guard: only the shop wallet may pay')
            if c.get('trusted_test') or req.get('testing'):
                return official.do(rg._Scoped(self.caps, {rg.ROLE: rg._Wallet(self.keys[rg.ROLE], rg._deny)}),
                                   dict(req, testing=True))
            if c.get('logic_sha256') not in approved:
                raise GuardRejected('amendment guard: executor logic hash is not parent-accepted')
            try:
                to, wei = req['to'], req['wei']
                if not isinstance(to, str) or not rg.ADDRESS.fullmatch(to) or type(wei) is not int or wei <= 0:
                    raise ValueError
                expect = (to, wei, bytes.fromhex((req.get('data') or '').removeprefix('0x')))
            except (KeyError, TypeError, ValueError):
                raise GuardRejected('amendment guard: malformed pay request') from None
            ledger, admitted = self.amendment_ledger, []

            def sign(tx):
                return ledger.sign(self.keys[rg.ROLE].account, tx, expect, c['logic_sha256'], unit_settled, admitted)
            tx_hash = official.do(rg._Scoped(self.caps, {rg.ROLE: rg._Wallet(self.keys[rg.ROLE], sign)}), req)
            ledger.record_confirmed(admitted[-1], tx_hash)
            return tx_hash
    Signer.__qualname__ = Signer.__name__ = 'ScopeAmendmentSigner'
    return Signer
