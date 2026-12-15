"""ROLLING_SALE r46 (owner chat 2026-12-08 "한도 올려" -> "2,000 tOKRW"). Run AFTER `ROLLING_ROUND=46 adopt.py adopt-code`.
  status | db-cap5 | write-approval
db-cap5        : refuses unless the adopted owner_batch (install_cap5) is loaded, no buyer GLOBAL.lock, unresolved == 0;
                 sqlite backup first, then owner_batch.install_cap5 (trigger text 1000 -> 2000 in one transaction).
write-approval : continuous-buy approval re-pinned (sources + lifetime_cap_wei 2000 + exact budget_increase record).
Never prints keys/tokens/JWT."""
import hashlib, json, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
ROOT = HERE.parents[2]
DB = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
STATE = D / 'CONTINUOUS_BUY_STATE'
APPROVAL = D / 'CONTINUOUS_BUY_APPROVAL.json'
OWNER = 'owner chat 2026-12-08 "한도 올려" -> chose "2,000 tOKRW" (after 2026-12-06 "예산 1000까지 올려")'


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def out(x):
    print(json.dumps(x, ensure_ascii=False, indent=1, default=str))


def load_ob():
    sys.path[:0] = [str(D)]
    import owner_batch as ob
    return ob


def status():
    ob = load_ob()
    con = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    try:
        s = ob.ledger_status(con)
        cap = ob.lifetime_cap_wei(con) if hasattr(ob, 'lifetime_cap_wei') else ob.CAP_WEI
    finally:
        con.close()
    out({'committed_tOKRW': s['committed_wei'] / 1e18, 'remaining_tOKRW': s['remaining_wei'] / 1e18,
         'unresolved': s['unresolved'], 'effective_cap_tOKRW': cap / 1e18, 'lock': (STATE / 'GLOBAL.lock').exists()})
    return 0


def db_cap5():
    ob = load_ob()
    if Path(ob.__file__).resolve().parent != D.resolve() or not hasattr(ob, 'install_cap5'):
        out({'db_cap': 'REFUSED', 'why': 'adopted_owner_batch_not_loaded'}); return 4
    if (STATE / 'GLOBAL.lock').exists():
        out({'db_cap': 'REFUSED', 'why': 'buyer_lock_present'}); return 4
    pre = sha(DB)
    bk = HERE / ('ledger_backup_pre_cap2000_%d.sqlite3' % int(time.time()))
    src = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True); dst = sqlite3.connect(str(bk))
    src.backup(dst); src.close(); dst.close()
    con = ob.connect(DB)
    try:
        before = ob.ledger_status(con)
        if before['unresolved'] != 0:
            out({'db_cap': 'REFUSED', 'why': 'unresolved_nonzero', 'before': before}); return 4
        proof = ob.install_cap5(con, {'accepted': True, 'approved_by': OWNER,
                                      'scope': 'lifetime all-in auto-buy cap 1000 -> 2000 tOKRW; nothing else'}, time.time())
        after = ob.ledger_status(con)
        integ = con.execute('pragma integrity_check').fetchone()[0]
    finally:
        con.close()
    rec = {'backup': str(bk), 'backup_sha256': sha(bk), 'db_pre_sha256': pre, 'db_post_sha256': sha(DB),
           'before': before, 'install': proof, 'after': after, 'integrity': integ}
    (HERE / 'DB_CAP2000_RECEIPT.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    out({'before_remaining_tOKRW': before['remaining_wei'] / 1e18, 'after_remaining_tOKRW': after['remaining_wei'] / 1e18,
         'committed_unchanged': before['committed_wei'] == after['committed_wei'], 'integrity': integ,
         'replaced': proof['replaced_triggers'], 'backup': bk.name})
    return 0


def write_approval():
    sys.path[:0] = [str(D)]
    import continuous_owner_buy as C
    R = C.load_runner()
    keep = HERE / 'CONTINUOUS_BUY_APPROVAL.before_cap2000.json'
    if APPROVAL.exists() and not keep.exists():
        keep.write_bytes(APPROVAL.read_bytes())
    a = C.template(R)
    a.update(accepted=True, approved_by=OWNER,
             change='lifetime all-in auto-buy cap 1000 -> 2000 tOKRW (owner_batch.install_cap5); goods-only, cost floor, '
                    'Market AI decisions unchanged')
    APPROVAL.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding='utf-8')
    out({'approval': 'written', 'problems': C.approval_problems(R)}); return 0


if __name__ == '__main__':
    sys.exit({'status': status, 'db-cap5': db_cap5, 'write-approval': write_approval}[sys.argv[1]]())
