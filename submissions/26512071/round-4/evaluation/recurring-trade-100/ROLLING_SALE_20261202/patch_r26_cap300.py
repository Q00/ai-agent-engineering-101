"""ROLLING_SALE round 26 (owner chat 2026-12-03 "예산 300으로 올려줘"): lifetime all-in auto-buy cap 200 -> 300 tOKRW.
r12's install_cap is one-shot (batch_cap_install is immutable, refuses a second install). r26 adds a SECOND immutable
step on top of it, same shape:
 owner_batch.py  LIFETIME_PREV_WEI = 200 (the r12 step, unchanged semantics), LIFETIME_WEI = 300.
                 install_cap()  keeps r12 behaviour (100 -> PREV) - never used again on the live DB.
                 install_cap2() requires the r12 row == (CAP, PREV) and live guard text == PREV, then in ONE IMMEDIATE
                 transaction swaps only batch_guard / batch_liability_* text PREV -> LIFETIME and inserts the immutable
                 batch_cap_install2 row (PREV, LIFETIME). Every other schema object and every row unchanged.
                 lifetime_cap_wei(): LIFETIME only if row2 == (PREV, LIFETIME) and text == LIFETIME; else PREV if only
                 the r12 row and text == PREV; else the ORIGINAL CAP (never wider than what the DB guard enforces).
 continuous_owner_buy.py  BUDGET_INCREASE / template record the new owner chat, 100 -> 300.
Preimages == live: owner_batch 1e8bf66b381a988e, continuous_owner_buy 21d571c507364f65."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
(HERE / 'preserved_r25').mkdir(exist_ok=True)
for n, pre in (('owner_batch.py', '1e8bf66b381a988e'), ('continuous_owner_buy.py', '21d571c507364f65')):
    assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(D / n, HERE / 'preserved_r25' / n)
    shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'owner_batch.py', [
("""LIFETIME_WEI = 200 * 10**18
""", """LIFETIME_PREV_WEI = 200 * 10**18
# ROLLING_SALE r26 (owner chat 2026-12-03 "예산 300으로 올려줘"): second owner raise PREV -> LIFETIME, effective only
# after install_cap2() swapped the guard triggers again (see lifetime_cap_wei).
LIFETIME_WEI = 300 * 10**18
"""),
("""    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_WEI))]:
        return CAP_WEI
    return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
""", """    if con.execute('select from_wei, to_wei from batch_cap_install').fetchall() != [(str(CAP_WEI), str(LIFETIME_PREV_WEI))]:
        return CAP_WEI
    if 'batch_cap_install2' in names:                                    # r26
        if con.execute('select from_wei, to_wei from batch_cap_install2').fetchall() != [(str(LIFETIME_PREV_WEI), str(LIFETIME_WEI))]:
            return CAP_WEI
        return LIFETIME_WEI if _cap_text_ok(con, names, LIFETIME_WEI) else CAP_WEI
    return LIFETIME_PREV_WEI if _cap_text_ok(con, names, LIFETIME_PREV_WEI) else CAP_WEI
"""),
("""    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_WEI))
    swap = sorted(n for n in old if old[n] != new[n])""",
 """    new = _trigger_stmts(batch_ddl(has_amend, voids=True, recons=True, cap_wei=LIFETIME_PREV_WEI))
    swap = sorted(n for n in old if old[n] != new[n])"""),
("""                    (CAP_SCHEMA_VERSION, str(CAP_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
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
""", """                    (CAP_SCHEMA_VERSION, str(CAP_WEI), str(LIFETIME_PREV_WEI), canon(record), sha(record), now))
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
    \"\"\"create table batch_cap_install2(id integer primary key check(id = 1), version text not null,
        from_wei text not null, to_wei text not null, record blob not null, record_sha256 text not null,
        installed real not null)\"\"\",
] + [f"create trigger batch_cap_install2_no_{op} before {op} on batch_cap_install2 begin select raise(abort, 'immutable'); end"
     for op in ('update', 'delete')]


def install_cap2(con, record, now):
    \"\"\"r26 owner-approved second raise PREV -> LIFETIME (owner chat 2026-12-03 "예산 300으로 올려줘"). Requires the r12
    row == (CAP, PREV) and the live guard text == PREV; swaps ONLY batch_guard / batch_liability_* text to LIFETIME and
    inserts the immutable batch_cap_install2 row, in one IMMEDIATE transaction; every other object and row unchanged.\"\"\"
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
        for x in CAP2_DDL:
            con.execute(x)
        for n in swap:
            con.execute(new[n])
        con.execute('insert into batch_cap_install2 values (1, ?, ?, ?, ?, ?, ?)',
                    (CAP2_SCHEMA_VERSION, str(LIFETIME_PREV_WEI), str(LIFETIME_WEI), canon(record), sha(record), now))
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
"""),
])

patch(HERE / 'staged' / 'continuous_owner_buy.py', [
("""BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"', 'from_wei': str(ob.CAP_WEI),""",
 """BUDGET_INCREASE = {'owner_chat': '2026-12-02 "더 공격적으로" -> "+100 (총 200)"; 2026-12-03 "예산 300으로 올려줘"',
                   'from_wei': str(ob.CAP_WEI),"""),
("""            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 tOKRW (same DB, install_cap trigger swap); no other increase.',""",
 """            'cap': 'Owner-raised lifetime all-in cap 100 -> 200 -> 300 tOKRW (same DB, install_cap + install_cap2 '
                   'trigger swaps); no other increase.',"""),
])
for n in ('owner_batch.py', 'continuous_owner_buy.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
