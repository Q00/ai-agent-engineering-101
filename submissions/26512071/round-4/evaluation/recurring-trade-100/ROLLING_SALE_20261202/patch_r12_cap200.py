"""ROLLING_SALE round 12 (owner chat 2026-12-02: "더 공격적으로" -> picked "+100 (총 200)"): the owner raised the
all-in lifetime auto-buy cap from 100 to 200 tOKRW (wallet balance ~4,902 tOKRW).
owner_batch: CAP_WEI stays the ORIGINAL anchor (hold-install record, quote gate equality). New LIFETIME_WEI = 200 tOKRW
becomes effective only after install_cap() - an evidence-recorded migration of the same shape as install_reconciles -
swaps the batch_guard / batch_liability_* trigger text from the 100 text to the 200 text (one IMMEDIATE transaction,
every row unchanged). ledger_status.remaining uses lifetime_cap_wei(con): 200 only when the cap row AND the live
trigger text both say 200, else the original 100 (fail-safe: never wider than the DB guard).
continuous_owner_buy: the approval pins lifetime_cap_wei = LIFETIME_WEI and budget_increase = the exact owner record.
Patches STAGED copies only (preimages == live)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
PRE = {D / 'owner_batch.py': '970c414eb7eb8987', D / 'continuous_owner_buy.py': '2a48693a15d29ff9'}
for p, h in PRE.items():
    assert hashlib.sha256(p.read_bytes()).hexdigest().startswith(h), p
(HERE / 'preserved_r11').mkdir(exist_ok=True)
for p in PRE:
    shutil.copyfile(p, HERE / 'preserved_r11' / p.name)
    shutil.copyfile(p, HERE / 'staged' / p.name)
OB, CB = HERE / 'staged' / 'owner_batch.py', HERE / 'staged' / 'continuous_owner_buy.py'

patch(OB, [
("""CAP_WEI = 100 * 10**18
""", """CAP_WEI = 100 * 10**18
# ROLLING_SALE r12 (owner chat 2026-12-02 "+100 (총 200)"): owner-raised all-in lifetime cap. CAP_WEI stays the ORIGINAL
# anchor; LIFETIME_WEI is effective only after install_cap() swapped the DB guard triggers (see lifetime_cap_wei).
LIFETIME_WEI = 200 * 10**18
"""),
("""def _exceeds(tables, new, voids=False):
""", """def _exceeds(tables, new, voids=False, cap_hi=CAP_HI):
"""),
("""    return f"(({h}) + ({lo}) / {_E12} > {CAP_HI} or (({h}) + ({lo}) / {_E12} = {CAP_HI} and ({lo}) % {_E12} > 0))"
""", """    return f"(({h}) + ({lo}) / {_E12} > {cap_hi} or (({h}) + ({lo}) / {_E12} = {cap_hi} and ({lo}) % {_E12} > 0))"
"""),
("""def batch_ddl(has_amend, voids=False, recons=False):
""", """def batch_ddl(has_amend, voids=False, recons=False, cap_wei=CAP_WEI):
"""),
("""            select raise(abort, 'global: lifetime 100 tOKRW all-in exceeded') where {_exceeds(every, 'new.total_wei', voids)};
""", """            select raise(abort, 'global: lifetime {cap_wei // 10**18} tOKRW all-in exceeded') where {_exceeds(every, 'new.total_wei', voids, cap_wei // _E12)};
"""),
("""            select raise(abort, 'global: lifetime 100 tOKRW all-in exceeded (incl. batch)')
                where {_exceeds(every, 'new.total_wei', voids)};
""", """            select raise(abort, 'global: lifetime {cap_wei // 10**18} tOKRW all-in exceeded (incl. batch)')
                where {_exceeds(every, 'new.total_wei', voids, cap_wei // _E12)};
"""),
("""    return dict(committed_wei=spent, remaining_wei=CAP_WEI - spent, unresolved=unresolved)
""", """    return dict(committed_wei=spent, remaining_wei=lifetime_cap_wei(con) - spent, unresolved=unresolved)
"""),
("""def reconcile_unit(con, unit_id, evidence, now):
""", """CAP_SCHEMA_VERSION = 'owner-lifetime-cap-raise-v1'
CAP_DDL = [
    \"\"\"create table batch_cap_install(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)\"\"\",
] + [f"create trigger batch_cap_install_no_{op} before {op} on batch_cap_install begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def _cap_text_ok(con, names, cap_wei):
    want = _trigger_stmts(batch_ddl('amend_intents' in names, voids='batch_voids' in names,
                                    recons='batch_reconciles' in names, cap_wei=cap_wei))
    live = dict(con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
    names_ = [n for n in want if n == 'batch_guard' or n.startswith('batch_liability_')]
    return bool(names_) and all(live.get(n) == 'CREATE TRIGGER' + want[n].strip()[len('create trigger'):] for n in names_)


def lifetime_cap_wei(con):
    \"\"\"r12: effective all-in cap. LIFETIME_WEI only when the immutable cap row records exactly CAP_WEI -> LIFETIME_WEI
    AND every live guard trigger carries exactly the LIFETIME_WEI text; otherwise the ORIGINAL CAP_WEI (never wider
    than what the DB guard enforces).\"\"\"
    names = _tables(con)
    if 'batch_cap_install' not in names:
        return CAP_WEI
    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_WEI))]:
        return CAP_WEI
    return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI


def install_cap(con, record, now):
    \"\"\"r12 owner-approved cap raise (same shape as install_reconciles): creates batch_cap_install and REPLACES only the
    batch_guard / batch_liability_* trigger text CAP_WEI -> LIFETIME_WEI, after proving the live text is exactly the
    CAP_WEI text. One IMMEDIATE transaction; every other schema object and every row unchanged.\"\"\"
    names = _tables(con)
    if 'batch_reconciles' not in names or 'batch_voids' not in names:
        raise Halt('reconciles_not_installed')
    if 'batch_cap_install' in names:
        raise Halt('cap_already_installed')
    if not isinstance(record, dict) or record.get('accepted') is not True:
        raise Halt('cap_install_record_not_accepted')
    has_amend = 'amend_intents' in names
    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True))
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
        for x in CAP_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP_SCHEMA_VERSION, str(CAP_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_WEI, 'cap not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))


def reconcile_unit(con, unit_id, evidence, now):
"""),
])

patch(CB, [
("""GAS_RESERVE_CREDITS = 1200""", """# ROLLING_SALE r12: the owner's explicit cap raise (exact record; any other budget_increase value is refused).
BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"', 'from_wei': str(ob.CAP_WEI),
                   'to_wei': str(ob.LIFETIME_WEI)}
GAS_RESERVE_CREDITS = 1200"""),
("""'lifetime_cap_wei': str(ob.CAP_WEI),""", """'lifetime_cap_wei': str(ob.LIFETIME_WEI),"""),
("""    if a.get('budget_increase') is not False:
        p.append('budget_increase_not_false')""", """    if a.get('budget_increase') != BUDGET_INCREASE:
        p.append('budget_increase_not_owner_record')"""),
("""    return {'accepted': False, 'budget_increase': False, **pins(R),""",
 """    return {'accepted': False, 'budget_increase': dict(BUDGET_INCREASE), **pins(R),"""),
("""            'cap': 'Original lifetime100 all-in cap only; no new DB, no fresh allowance, no increase.',""",
 """            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 tOKRW (same DB, install_cap trigger swap); no other increase.',"""),
])
for p in (OB, CB):
    print(p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16])
