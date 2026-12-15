"""ROLLING_SALE round 33 (owner chat 2026-12-06 "예산 1000까지 올려"): lifetime all-in auto-buy cap 500 -> 1000 tOKRW.
Fourth immutable step on top of r12 (100->200), r26 (200->300), r32 (300->500), same shape:
 owner_batch.py  LIFETIME3_WEI = 500 (r32 step; install_cap3 now references it), LIFETIME_WEI = 1000 (new).
                 install_cap4() requires rows 1-3 == (CAP,PREV),(PREV,LIFETIME2),(LIFETIME2,LIFETIME3) and live guard text ==
                 LIFETIME3, then in ONE IMMEDIATE transaction swaps only batch_guard / batch_liability_* text to LIFETIME and
                 inserts the immutable batch_cap_install4 row (LIFETIME3, LIFETIME).
                 lifetime_cap_wei(): LIFETIME only if row4 == (LIFETIME3, LIFETIME) and text == LIFETIME; else previous rules.
 continuous_owner_buy.py  BUDGET_INCREASE / template record the new owner chat, 100 -> 1000.
Preimages == live: owner_batch 3facc3af9df11fbe, continuous_owner_buy 390a1d0e06204429."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
(HERE / 'preserved_r32').mkdir(exist_ok=True)
for n, pre in (('owner_batch.py', '3facc3af9df11fbe'), ('continuous_owner_buy.py', '390a1d0e06204429')):
    assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(D / n, HERE / 'preserved_r32' / n)
    shutil.copyfile(D / n, HERE / 'staged' / n)

CAP4_CODE = '''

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
        for x in CAP4_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install4 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP4_SCHEMA_VERSION, str(LIFETIME3_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_WEI, 'cap4 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))
'''

CAP3_TAIL_OLD = """                    (CAP3_SCHEMA_VERSION, str(LIFETIME2_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_WEI, 'cap3 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))
"""
CAP3_TAIL_NEW = CAP3_TAIL_OLD.replace("str(LIFETIME2_WEI), str(LIFETIME_WEI), canon", "str(LIFETIME2_WEI), str(LIFETIME3_WEI), canon") \
    .replace("lifetime_cap_wei(con) == LIFETIME_WEI, 'cap3", "lifetime_cap_wei(con) == LIFETIME3_WEI, 'cap3") + CAP4_CODE

patch(HERE / 'staged' / 'owner_batch.py', [
("""LIFETIME_WEI = 500 * 10**18
""", """LIFETIME3_WEI = 500 * 10**18
# ROLLING_SALE r33 (owner chat 2026-12-06 "예산 1000까지 올려"): fourth owner raise LIFETIME3 -> LIFETIME, effective only
# after install_cap4() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME_WEI = 1000 * 10**18
"""),
("""        if 'batch_cap_install3' in names:                                # r32
            if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME_WEI))]:
                return CAP_WEI
            return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
""", """        if 'batch_cap_install3' in names:                                # r32
            if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME3_WEI))]:
                return CAP_WEI
            if 'batch_cap_install4' in names:                            # r33
                if con.execute('select from_wei, to_wei from batch_cap_install4').fetchall() != [(str(LIFETIME3_WEI), str(LIFETIME_WEI))]:
                    return CAP_WEI
                return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
            return LIFETIME3_WEI if _cap_text_ok(con, names, LIFETIME3_WEI) else CAP_WEI
"""),
("""    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME2_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_WEI))""",
 """    old = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME2_WEI))
    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME3_WEI))"""),
(CAP3_TAIL_OLD, CAP3_TAIL_NEW),
])

patch(HERE / 'staged' / 'continuous_owner_buy.py', [
("""                                 '2026-12-06 "500까지 하자"',""",
 """                                 '2026-12-06 "500까지 하자"; 2026-12-06 "예산 1000까지 올려"',"""),
("""            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 -> 500 tOKRW (same DB, install_cap + install_cap2 '
                   '+ install_cap3 trigger swaps); no other increase.',""",
 """            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 -> 500 -> 1000 tOKRW (same DB, install_cap + '
                   'install_cap2 + install_cap3 + install_cap4 trigger swaps); no other increase.',"""),
])
for n in ('owner_batch.py', 'continuous_owner_buy.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
