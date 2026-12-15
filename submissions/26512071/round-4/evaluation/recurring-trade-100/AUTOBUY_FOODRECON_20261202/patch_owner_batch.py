"""AUTOBUY_FOODRECON_20261202 (owner chat 2026-12-02 "더 사서 더 팔아봐"): patch the TESTBED owner_batch.py.
(1) food certificate rule = official market_kit.check_accept: a food cert carries grade null (grade is derived from
    expires_at); require null cert grade + market unit grade in A/B/C + exact expiry binding + signature. Goods unchanged.
(2) evidence-bound reconciliation of a signed, chain-SUCCESS batch unit whose outcome row is 'unknown' only because of a
    local fact rule (append-only: new table batch_reconciles; the unknown outcome row stays). Reconciled = resolved, still
    fully SPENT (the cap counts it). Trigger text swapped exactly like install_voids."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b'\r\n' in raw
s = raw.decode('utf-8').replace('\r\n', '\n')


def rep(old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f'anchor count {n} != {count}: {old[:70]!r}')
    s = s.replace(old, new)


# (1) food certificate grade rule
rep("""    if not isinstance(c.get('grade'), str) or not c['grade'] or c['grade'] != unit.get('grade'):
        return 'cert_grade_binding'
""", """    if kind == 'food' and c.get('grade') is None:
        # AUTOBUY_FOODRECON_20261202: market food certs carry grade null; the grade is derived from expires_at
        # (official market_kit.check_accept). The unit grade must still be a market grade; expiry binds below.
        if unit.get('grade') not in ('A', 'B', 'C'):
            return 'cert_grade_binding'
    elif not isinstance(c.get('grade'), str) or not c['grade'] or c['grade'] != unit.get('grade'):
        return 'cert_grade_binding'
""")

# (2a) reconciled units are resolved (never un-spent)
rep('''_VOID_X = "not exists(select 1 from batch_voids v where v.unit_id = x.id)"
''', '''_VOID_X = "not exists(select 1 from batch_voids v where v.unit_id = x.id)"
# AUTOBUY_FOODRECON_20261202: a signed unit with an evidence-bound reconcile row (chain SUCCESS, exact tx/value/nonce,
# unit in shop inventory) is resolved. It stays SPENT. Only DBs that ran install_reconciles() get this trigger text.
_RECON_X = "not exists(select 1 from batch_reconciles r where r.unit_id = x.id)"
''')
rep('''def _unresolved(pairs, voids=False):
    return '(' + ' or '.join(f"exists(select 1 from {i} x where not exists(select 1 from {o} y where y.intent_id = x.id "
                              f"and y.status = 'confirmed')"
                              + (f" and {_VOID_X}" if voids and i == 'batch_units' else '') + ")"
                              for i, o in pairs) + ')'
''', '''def _unresolved(pairs, voids=False, recons=False):
    return '(' + ' or '.join(f"exists(select 1 from {i} x where not exists(select 1 from {o} y where y.intent_id = x.id "
                              f"and y.status = 'confirmed')"
                              + (f" and {_VOID_X}" if voids and i == 'batch_units' else '')
                              + (f" and {_RECON_X}" if recons and i == 'batch_units' else '') + ")"
                              for i, o in pairs) + ')'
''')
rep("def batch_ddl(has_amend, voids=False):\n", "def batch_ddl(has_amend, voids=False, recons=False):\n")
rep("where {_unresolved(allp, voids)};", "where {_unresolved(allp, voids, recons)};")
rep("where {_unresolved([('batch_units', 'batch_outcomes')], voids)};",
    "where {_unresolved([('batch_units', 'batch_outcomes')], voids, recons)};")

# (2b) ledger_status
rep("""    voids = 'batch_voids' in names
    spent = sum(""", """    voids = 'batch_voids' in names
    recons = 'batch_reconciles' in names
    spent = sum(""")
rep("""                                 + (f" and {_VOID_X}" if voids and i == 'batch_units' else '')).fetchone()[0]
                     for i, o in pairs if i in names)""", """                                 + (f" and {_VOID_X}" if voids and i == 'batch_units' else '')
                                 + (f" and {_RECON_X}" if recons and i == 'batch_units' else '')).fetchone()[0]
                     for i, o in pairs if i in names)""")

# (2c) DDL + install + reconcile_unit, appended
s = s.rstrip('\n') + '''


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
        assert {k: v for k, v in rows_after[1].items() if k not in ('batch_recon_install', 'batch_reconciles')} \\
            == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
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
'''
out = s.encode('utf-8')
if crlf:
    out = out.replace(b'\n', b'\r\n')
p.write_bytes(out)
print('patched', p)
