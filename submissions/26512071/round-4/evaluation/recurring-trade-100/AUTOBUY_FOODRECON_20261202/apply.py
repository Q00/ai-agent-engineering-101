"""AUTOBUY_FOODRECON_20261202 (owner chat 2026-12-02 "더 사서 더 팔아봐"). One subcommand per step; nothing loops;
never prints keys/tokens/JWT.
  status | adopt-code | restore-code | db-recon EVIDENCE.json | archive-latch | write-approval
adopt-code : CAS owner_batch.py (bdb71491 -> testbed OBTB_0202 bytes, food cert rule + reconcile) and add
             test_foodrecon.py; originals preserved under preserved/.
db-recon   : sqlite backup first, then owner_batch.install_reconciles + reconcile_unit(3, evidence). The unknown outcome
             row stays; the unit stays fully spent (lifetime 100 cap unchanged)."""
import hashlib, json, os, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parent
D = B / 'OWNER_BATCH_1575881874717548565'
T = B / 'OBTB_0202'
ROOT = HERE.parents[2]
DB = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
STATE = D / 'CONTINUOUS_BUY_STATE'
APPROVAL = D / 'CONTINUOUS_BUY_APPROVAL.json'
FILES = {'owner_batch.py': 'bdb7149132db8690', 'test_foodrecon.py': None}
POST = {'owner_batch.py': '970c414eb7eb8987'}
JOURNAL = HERE / 'journal_code.json'
UNIT = 3


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def out(x):
    print(json.dumps(x, ensure_ascii=False, indent=1, default=str))


def adopt_code():
    pre = {n: sha(D / n) for n in FILES}
    bad = {n: (pre[n] or 'absent')[:16] for n, h in FILES.items()
           if (h is None and pre[n] is not None) or (h is not None and not (pre[n] or '').startswith(h))}
    src_bad = {n: (sha(T / n) or '')[:16] for n, h in POST.items() if not (sha(T / n) or '').startswith(h)}
    if bad or src_bad:
        out({'adopt': 'REFUSED', 'unexpected_preimage': bad, 'unexpected_source': src_bad}); return 4
    (HERE / 'preserved').mkdir(exist_ok=True)
    rec = {}
    for n in FILES:
        if pre[n]:
            (HERE / 'preserved' / n).write_bytes((D / n).read_bytes())
        src = (T / n).read_bytes().replace(b'\r\n', b'\n')
        if pre[n] and b'\r\n' in (D / n).read_bytes():
            src = src.replace(b'\n', b'\r\n')
        if sha(D / n) != pre[n]:
            JOURNAL.write_text(json.dumps(rec, indent=1)); out({'adopt': 'CONFLICT', 'file': n}); return 5
        tmp = D / (n + '.foodrecon.tmp'); tmp.write_bytes(src); os.replace(tmp, D / n)
        rec[n] = {'pre': pre[n], 'post': sha(D / n)}
    JOURNAL.write_text(json.dumps(rec, indent=1))
    out({'adopt': 'done', 'files': {n: (v['pre'] or 'none')[:12] + ' -> ' + v['post'][:12] for n, v in rec.items()}})
    return 0


def restore_code():
    rec = json.loads(JOURNAL.read_text()); res = {}
    for n, v in rec.items():
        if sha(D / n) != v['post']:
            res[n] = 'FOREIGN_LEFT_UNTOUCHED'; continue
        if v['pre']:
            (D / n).write_bytes((HERE / 'preserved' / n).read_bytes())
        else:
            (D / n).unlink()
        res[n] = 'restored'
    out({'restore': res}); return 0


def db_recon(evidence_path):
    sys.path[:0] = [str(D)]
    import owner_batch as ob
    if Path(ob.__file__).resolve().parent != D.resolve() or not hasattr(ob, 'install_reconciles'):
        out({'db_recon': 'REFUSED', 'why': 'adopted_owner_batch_not_loaded'}); return 4
    if (STATE / 'GLOBAL.lock').exists():
        out({'db_recon': 'REFUSED', 'why': 'buyer_lock_present'}); return 4
    ev = json.loads(Path(evidence_path).read_text(encoding='utf-8'))
    pre = sha(DB)
    bk = HERE / ('ledger_backup_%d.sqlite3' % int(time.time()))
    src = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    dst = sqlite3.connect(str(bk))
    src.backup(dst); src.close(); dst.close()
    con = ob.connect(DB)
    try:
        before = ob.ledger_status(con)
        if before['unresolved'] != 1:
            out({'db_recon': 'REFUSED', 'why': 'unexpected_unresolved', 'before': before}); return 4
        proof = ob.install_reconciles(con, {'accepted': True, 'approved_by': 'owner chat 2026-12-02 "더 사서 더 팔아봐"',
                                            'scope': 'reconcile signed chain-success batch unit 3 (q-57768e7c911a83cc) only'},
                                      time.time())
        evsha = ob.reconcile_unit(con, UNIT, ev, time.time())
        after = ob.ledger_status(con)
        integ = con.execute('pragma integrity_check').fetchone()[0]
    finally:
        con.close()
    rec = {'backup': str(bk), 'backup_sha256': sha(bk), 'db_pre_sha256': pre, 'db_post_sha256': sha(DB),
           'before': before, 'install': proof, 'evidence': ev, 'evidence_sha256': evsha, 'after': after,
           'integrity': integ}
    (HERE / 'DB_RECON_RECEIPT.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str),
                                               encoding='utf-8')
    out({k: rec[k] for k in ('before', 'after', 'integrity')} | {'replaced': proof['replaced_triggers'],
                                                                  'backup': bk.name})
    return 0


def archive_latch():
    if (STATE / 'GLOBAL.lock').exists():
        out({'archive': 'REFUSED', 'why': 'buyer_lock_present'}); return 4
    src, dst = STATE / 'LATCH.json', STATE / 'LATCH.reconciled_20261202c_foodcert.json'
    if not src.exists():
        out({'archive': 'no_latch'}); return 0
    if dst.exists():
        out({'archive': 'REFUSED', 'why': 'archive_name_taken'}); return 4
    os.replace(src, dst)
    out({'archive': 'done', 'kept_as': dst.name}); return 0


def write_approval():
    sys.path[:0] = [str(D)]
    import continuous_owner_buy as C
    R = C.load_runner()
    keep = HERE / 'CONTINUOUS_BUY_APPROVAL.before_foodrecon.json'
    if APPROVAL.exists() and not keep.exists():
        keep.write_bytes(APPROVAL.read_bytes())
    a = C.template(R)
    a.update(accepted=True, approved_by='owner chat 2026-12-02: "Yes, resolve it" / "Yes, sunk cost" / "더 사서 더 팔아봐"',
             change='food certificate grade rule (official check_accept) + evidence-bound reconcile of chain-success '
                    'unit 3; same original lifetime100 DB, no budget increase')
    APPROVAL.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding='utf-8')
    out({'approval': 'written', 'problems': C.approval_problems(R)}); return 0


def status():
    out({'files': {n: (sha(D / n) or 'absent')[:16] for n in FILES}, 'db': (sha(DB) or '')[:16],
         'latch': (STATE / 'LATCH.json').exists(), 'lock': (STATE / 'GLOBAL.lock').exists()}); return 0


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'db-recon':
        sys.exit(db_recon(sys.argv[2]))
    sys.exit({'status': status, 'adopt-code': adopt_code, 'restore-code': restore_code,
              'archive-latch': archive_latch, 'write-approval': write_approval}[cmd]())
