"""ROLLING_SALE round 32 (owner chat 2026-12-06 "풀고 예산 올려" -> asked amount -> "400으로 (+100)" -> "500까지 하자"):
lifetime all-in auto-buy cap 300 -> 500 tOKRW. Third immutable step on top of r12 (100->200) and r26 (200->300), same shape:
 owner_batch.py  LIFETIME_PREV_WEI = 200 (r12), LIFETIME2_WEI = 300 (r26 step, install_cap2 now references it),
                 LIFETIME_WEI = 500 (new). install_cap3() requires row1 == (CAP, PREV), row2 == (PREV, LIFETIME2) and live
                 guard text == LIFETIME2, then in ONE IMMEDIATE transaction swaps only batch_guard / batch_liability_* text
                 to LIFETIME and inserts the immutable batch_cap_install3 row (LIFETIME2, LIFETIME).
                 lifetime_cap_wei(): LIFETIME only if row3 == (LIFETIME2, LIFETIME) and text == LIFETIME; LIFETIME2 if only
                 rows 1-2 and text == LIFETIME2; PREV if only row1 and text == PREV; else the ORIGINAL CAP (fail safe).
 continuous_owner_buy.py  BUDGET_INCREASE / template record the new owner chat, 100 -> 500.
Preimages == live: owner_batch dee272ca6b14a6dd, continuous_owner_buy 6f9bc0ed81568efb."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
(HERE / 'preserved_r31').mkdir(exist_ok=True)
for n, pre in (('owner_batch.py', 'dee272ca6b14a6dd'), ('continuous_owner_buy.py', '6f9bc0ed81568efb')):
    assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(D / n, HERE / 'preserved_r31' / n)
    shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'owner_batch.py', [
("""LIFETIME_WEI = 300 * 10**18
""", """LIFETIME2_WEI = 300 * 10**18
# ROLLING_SALE r32 (owner chat 2026-12-06 "500까지 하자"): third owner raise LIFETIME2 -> LIFETIME, effective only after
# install_cap3() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME_WEI = 500 * 10**18
"""),
("""    if 'batch_cap_install2' in names:                                    # r26
        if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME_WEI))]:
            return CAP_WEI
        return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
""", """    if 'batch_cap_install2' in names:                                    # r26
        if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI))]:
            return CAP_WEI
        if 'batch_cap_install3' in names:                                # r32
            if con.execute('select from_wei, to_wei from batch_cap_install3').fetchall() != [(str(LIFETIME2_WEI), str(LIFETIME_WEI))]:
                return CAP_WEI
            return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
        return LIFETIME2_WEI if _cap_text_ok(con, names, LIFETIME2_WEI) else CAP_WEI
"""),
("""    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_WEI))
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
        for x in CAP2_DDL:""",
 """    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME2_WEI))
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
        for x in CAP2_DDL:"""),
("""                    (CAP2_SCHEMA_VERSION, str(LIFETIME_PREV_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
        after = set(con.execute("select type, name, sql from sqlite_master"))
        assert all(x in after for x in before), 'pre-existing schema object changed'
        rows_after = (_money_snapshot(con, names), _batch_snapshot(con, names))
        assert rows_after[1] == rows_before[1] and rows_after[0] == rows_before[0], 'original/batch rows changed'
        assert lifetime_cap_wei(con) == LIFETIME_WEI, 'cap2 not effective after swap'
        con.execute('commit')
    except BaseException:
        con.execute('rollback')
        raise
    return dict(rows_sha256_before=sha(rows_before), replaced_triggers=swap,
                added=sorted(n for _, n, _ in after - before if n not in swap))
""", """                    (CAP2_SCHEMA_VERSION, str(LIFETIME_PREV_WEI), str(LIFETIME2_WEI), canon(record), sha(record), now))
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
    \"\"\"create table batch_cap_install3(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)\"\"\",
] + [f"create trigger batch_cap_install3_no_{op} before {op} on batch_cap_install3 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap3(con, record, now):
    \"\"\"r32 owner-approved third raise LIFETIME2 -> LIFETIME (owner chat 2026-12-06 "500까지 하자"). Requires rows 1-2 ==
    (CAP, PREV), (PREV, LIFETIME2) and the live guard text == LIFETIME2; swaps ONLY batch_guard / batch_liability_* text to
    LIFETIME and inserts the immutable batch_cap_install3 row, in one IMMEDIATE transaction; every other object and row
    unchanged.\"\"\"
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
        for x in CAP3_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install3 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP3_SCHEMA_VERSION, str(LIFETIME2_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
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
"""),
])

patch(HERE / 'staged' / 'continuous_owner_buy.py', [
("""BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"; 2026-12-03 "예산 300으로 올려줘"',""",
 """BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"; 2026-12-03 "예산 300으로 올려줘"; '
                                 '2026-12-06 "500까지 하자"',"""),
("""            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 tOKRW (same DB, install_cap + install_cap2 '
                   'trigger swaps); no other increase.',""",
 """            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 -> 500 tOKRW (same DB, install_cap + install_cap2 '
                   '+ install_cap3 trigger swaps); no other increase.',"""),
])
for n in ('owner_batch.py', 'continuous_owner_buy.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
