"""Scope amendment apply / check tool. DEFAULT IS CHECK-ONLY (read-only; opens the production ledger with mode=ro).

  scope_apply.py [--check]                               verify sources/deps/staged hashes + read-only ledger state
  scope_apply.py --migrate --parent-accepted <approval>  PARENT ONLY: append the amendment tables/record to the SAME
                                                         production DB (never initialize, never reset). Requires
                                                         check to pass and an approval with accepted=true AND
                                                         execution_accepted=true bound to record sha + base init_id.
  scope_apply.py --plan                                  print the remaining activation steps (no writes)
Nothing here installs a tool, registers a SKU, changes runtime routing, restarts an actor, reserves or pays.
"""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
sys.path[:0] = [str(STAGE), str(ROOT)]
import recurring_trade_guard as rg  # noqa: E402
import scope_amendment_guard as sa  # noqa: E402
import scope_routing as sr  # noqa: E402
import scope_forge_gate as fg  # noqa: E402

GUARD_SHA = '51ed97fb1b3f83e2beb1a1c333fc83a6eaec5e43c7c4dd32024696f3354e931f'
RECORD = STAGE / 'OWNER_SCOPE_AMENDMENT.json'
RECEIPT = STAGE / 'ENGINEERING_RECEIPT.json'


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def check():
    base = json.loads((STAGE / 'SOURCE_BASELINE.json').read_text(encoding='utf-8'))
    out = {'mode': 'check-only', 'problems': []}
    drift = {n: dict(expected=v['sha256'], actual=sha(ROOT / n)) for n, v in base['files'].items()
             if sha(ROOT / n) != v['sha256']}
    if sha(ROOT / 'recurring_trade_guard.py') != GUARD_SHA:
        out['problems'].append('original_guard_not_byte_identical')
    if drift:
        out['problems'].append('production_source_drift_since_baseline')
    deps = sr.dependency_problems(ROOT)
    if deps:
        out['problems'].append('frozen_dependency_drift')
    staged = {}
    try:
        staged = json.loads(RECEIPT.read_text(encoding='utf-8'))['staged_files']
        wiring = STAGE / 'WIRING_STAGED_PINS.json'          # staged wiring deltas (ROOT baseline stays original)
        if wiring.exists():
            staged.update(json.loads(wiring.read_text(encoding='utf-8')))
    except (OSError, ValueError, KeyError):
        out['problems'].append('engineering_receipt_missing')
    sdrift = {n: dict(expected=h, actual=sha(STAGE / n)) for n, h in staged.items() if sha(STAGE / n) != h}
    if sdrift:
        out['problems'].append('staged_source_drift')
    db = ROOT / '.kit' / rg.DB_NAME
    ledger = None
    if db.exists():
        con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
        try:
            ledger = sa.base_snapshot(con)
            tables = sa._tables(con)
        finally:
            con.close()
        ledger['migrated_tables_present'] = sorted(tables & set(sa._TABLES))
        ledger['anchor_present'] = db.with_name(rg.DB_NAME + sa.ANCHOR_SUFFIX).exists()
        ledger['init_id_marker'] = rg.RecurringLedger(ROOT).init_id()
        if ledger['init_id_marker'] != base['authority'][0]['init_id']:
            out['problems'].append('init_marker_mismatch')
        if ledger['authority'] != base['authority']:
            out['problems'].append('authority_row_changed')
    else:
        out['problems'].append('production_ledger_missing')
    out.update(source_drift=drift, dependency_drift=deps, staged_drift=sdrift, ledger=ledger,
               ledger_unchanged_since_baseline=bool(ledger) and ledger['sha256'] == base['snapshot_canonical_sha256'],
               scope_gate=fg.Gate(fg.LIVE).status(), record_sha256=sha(RECORD))
    out['ok'] = not out['problems']
    return out


def migrate(approval_path):
    c = check()
    if not c['ok']:
        raise SystemExit('refused: check failed %r' % c['problems'])
    if c['ledger']['migrated_tables_present'] or c['ledger']['anchor_present']:
        raise SystemExit('refused: already migrated; never re-migrate or reset')
    approval = Path(approval_path).read_bytes()
    init = c['ledger']['init_id_marker']
    res = sa.AmendmentLedger(ROOT, init).migrate(RECORD.read_bytes(), approval)
    after = check()
    rec = dict(migrated=True, result=res, check_after=after, approval_sha256=hashlib.sha256(approval).hexdigest(),
               migration_2=migrate_owned_binding(ROOT, init, sha(RECORD)))
    p = STAGE / 'MIGRATION_RECEIPT.json'
    with open(p, 'x', encoding='utf-8') as f:
        json.dump(rec, f, indent=2, default=str)
    return rec


def migrate_owned_binding(root, init_id, record_sha256):
    """Migration 2 (parent-only, after migration 1, SAME DB file/authority/init_id): appends exactly
    owned_integration.OWNED_BINDING_DDL (owned_invocations + immutability triggers + owned binding trigger replacing
    market_decisions_official_pending). Original authority/spend rows and the amendment approval are compared
    before/after inside the transaction; global spent/remaining must be identical. Never re-applied."""
    import owned_integration as oi
    led = oi.OwnedLedger(root, init_id, record_sha256)
    before = led.global_snapshot()
    con = led.connect()
    try:
        if 'owned_invocations' in sa._tables(con):
            raise sa.GuardRejected('migration 2 already applied; never re-migrate')
        con.execute('begin immediate')
        try:
            b0 = sa.base_snapshot(con)
            a0 = con.execute('select * from scope_amendment').fetchall()
            for s in oi.OWNED_BINDING_DDL:
                con.execute(s)
            if sa.base_snapshot(con) != b0 or con.execute('select * from scope_amendment').fetchall() != a0:
                raise sa.GuardRejected('migration 2 changed original rows; rolled back')
            con.execute('commit')
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise
    finally:
        con.close()
    after = led.global_snapshot()
    keep = ('spent_wei', 'remaining_wei', 'unresolved', 'revoked')
    if any(before.get(k) != after.get(k) for k in keep):
        raise sa.GuardRejected('global spent/remaining changed across migration 2')
    return dict(applied=True, ddl_sha256=hashlib.sha256(sa.canon(oi.OWNED_BINDING_DDL)).hexdigest(),
                global_before={k: str(before.get(k)) for k in keep}, global_after={k: str(after.get(k)) for k in keep})


PLAN = [
    '1 parent: review ENGINEERING_RECEIPT.json + CORRECTION_RECEIPT.json (author worker exited error_max_turns), run the '
    'four suites, scope_apply.py --check (ok=true). APPROVAL_TEMPLATE.json stays accepted=false/execution_accepted=false',
    '2 parent: write scope-generation-launch-v1 acceptance; launch scope_launch_gated.py --run (official market model '
    'forges scope_restock_100a: max 1 original + 1 correction; generation zero money). This generation gate does NOT '
    'require the production migration; old exhausted gate untouched',
    '3 parent: independent acceptance of the forged logic (archive5 anchors, quote gate pin, market_decision_id/sha '
    'preintent fields) -> PARENT_RUN_ACCEPTANCE',
    '4 engineering+parent: owned integration per NEXT_OWNED_INTEGRATION_BRIEF.md (server-owned official market decision '
    'writer replacing the INERT record_official_decision, signer composition, source transport, checkout/price '
    'registrations) -> separate parent acceptance',
    '5 parent ONLY AFTER 2-4 are accepted: copy APPROVAL_TEMPLATE.json -> PARENT_MIGRATION_APPROVAL.json, set '
    'accepted/execution_accepted true, scope_apply.py --migrate --parent-accepted PARENT_MIGRATION_APPROVAL.json '
    '(same DB, appends; old route unchanged)',
    '6 parent: deploy accepted runtime integration (amendment_signer + scope_routing.precheck); actor change is parent-owned',
    '7 first trade only after the pretrade plan in ENGINEERING_RECEIPT.json passes on fresh facts (>= 1800 s elapsed)',
]

if __name__ == '__main__':
    a = sys.argv[1:]
    if a in ([], ['--check']):
        r = check()
        print(json.dumps(r, indent=2, default=str))
        sys.exit(0 if r['ok'] else 1)
    if a == ['--plan']:
        print('\n'.join(PLAN))
        sys.exit(0)
    if len(a) == 3 and a[:2] == ['--migrate', '--parent-accepted']:
        print(json.dumps(migrate(a[2]), indent=2, default=str))
        sys.exit(0)
    sys.exit(__doc__)
