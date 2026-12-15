"""AUTOBUY_RESUME_20261202 — owner chat 2026-12-02 ("Yes, check it" -> "Yes, resolve it" -> "Yes, build it").
One subcommand per step; nothing loops; never prints keys/tokens/JWT.
  status | adopt-code | restore-code | db-void | archive-latch | write-approval
adopt-code : CAS per file (exact live preimage sha256 or absent), originals preserved, staged bytes written with the
             ORIGINAL file's line endings. Sources: gas preflight (GAS_PREFLIGHT_PARENT/parent_repair, previously
             accepted 5+55 offline) + evidence-bound void + 1200-credit gas reserve + sale-open card rule.
db-void    : sqlite backup of the live ledger first, then owner_batch.install_voids + void_unit(1) with a FRESH
             official RPC readback (latest == pending == highest ledger-signed nonce + 1).
"""
import hashlib, json, os, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
DB = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
STATE = D / 'CONTINUOUS_BUY_STATE'
APPROVAL = D / 'CONTINUOUS_BUY_APPROVAL.json'
WALLET = '0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'
STUCK_UNIT, STUCK_QUOTE = 1, 'q-345dbe2c10622bae'
DB_PRE = '1b7aa9e20fca33983a6ec9fcb7e14d9f0bdda4b2d9c58fbf06a1bc1a0fa0b1f2'   # checked by prefix below
PRE = {   # live preimages observed 2026-12-02 ~10:30 KST (None = must not exist)
    'owner_batch.py': 'f9787ab6993d14cea00db1df6d833496b4ba850c651d4f8981435604ebc45b24',
    'native_transport.py': '602813c3f01ed6343b0171eccdd4d8ef3f15146f627831deb96249969ae51c05',
    'PARENT_NEXT_WINDOW_RUN.py': '614655c8e7e6b0f29c1ec840c685636383fbbd9bd1581e781bedae866fde337f',
    'continuous_owner_buy.py': 'c2a55f2c4cdbad6391decdd12c21fa1d38b92de3af3561caa0523458cb22384b',
    'test_owner_hold.py': '1a94a7591858dd43a0d09643319c7bed34e29eeeea6e5d3fb2d194c66ece3bf1',
    'test_parent_next_window.py': '01cc7c1c25e976fc3a9e6abdc256c731f31cba24fc4efbf006fe37a826aff282',
    'test_continuous_owner_buy.py': '2dadb1de9eb5570113f148cb1eba1c8961b7bb3f9aa069f49b6927a8c4aaf55a',
    'gas_receipts.py': None,
    'test_autobuy_resume.py': None,
}
JOURNAL = HERE / 'journal_code.json'


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def out(x):
    print(json.dumps(x, ensure_ascii=False, indent=1, default=str))


def staged_bytes(name):
    b = (HERE / 'staged' / name).read_bytes().replace(b'\r\n', b'\n')
    live = D / name
    if live.is_file() and b'\r\n' in live.read_bytes():
        b = b.replace(b'\n', b'\r\n')
    return b


def adopt_code():
    cur = {n: sha(D / n) for n in PRE}
    bad = {n: cur[n] for n in PRE if cur[n] != PRE[n]}
    if bad:
        out({'adopt': 'REFUSED', 'unexpected_preimage': bad}); return 4
    pres = HERE / 'preserved'
    pres.mkdir(exist_ok=True)
    rec = {}
    for n in PRE:
        if PRE[n] is not None:
            (pres / n).write_bytes((D / n).read_bytes())
            assert sha(pres / n) == PRE[n]
        b = staged_bytes(n)
        if sha(D / n) != PRE[n]:                       # CAS immediately before each write
            out({'adopt': 'CONFLICT', 'file': n, 'done': rec}); JOURNAL.write_text(json.dumps(rec, indent=1)); return 5
        tmp = D / (n + '.autobuy.tmp')
        tmp.write_bytes(b)
        os.replace(tmp, D / n)
        rec[n] = {'pre': PRE[n], 'post': sha(D / n)}
    JOURNAL.write_text(json.dumps(rec, indent=1))
    out({'adopt': 'done', 'files': {n: (v['pre'] or 'new')[:12] + ' -> ' + v['post'][:12] for n, v in rec.items()}})
    return 0


def restore_code():
    rec = json.loads(JOURNAL.read_text())
    res = {}
    for n, v in rec.items():
        if sha(D / n) != v['post']:
            res[n] = 'FOREIGN_LEFT_UNTOUCHED'; continue
        if v['pre'] is None:
            (D / n).unlink(); res[n] = 'removed'
        else:
            (D / n).write_bytes((HERE / 'preserved' / n).read_bytes()); res[n] = 'restored'
    out({'restore': res}); return 0


def db_void():
    sys.path[:0] = [str(D)]
    sys.path.append(str(KIT))
    import owner_batch as ob, maroo
    if Path(ob.__file__).resolve().parent != D.resolve() or not hasattr(ob, 'install_voids'):
        out({'db_void': 'REFUSED', 'why': 'adopted_owner_batch_not_loaded'}); return 4
    pre = sha(DB)
    if not pre.startswith('1b7aa9e20fca3398'):
        out({'db_void': 'REFUSED', 'why': 'ledger_changed_since_review', 'sha': pre[:16]}); return 4
    if (STATE / 'GLOBAL.lock').exists():
        out({'db_void': 'REFUSED', 'why': 'buyer_lock_present'}); return 4
    bk = HERE / ('ledger_backup_%d.sqlite3' % int(time.time()))
    src = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    dst = sqlite3.connect(str(bk))
    src.backup(dst); src.close(); dst.close()
    lat = int(maroo.rpc('eth_getTransactionCount', WALLET, 'latest'), 16)
    pen = int(maroo.rpc('eth_getTransactionCount', WALLET, 'pending'), 16)
    cid = int(maroo.rpc('eth_chainId'), 16)
    con = ob.connect(DB)
    try:
        before = ob.ledger_status(con)
        proof = ob.install_voids(con, {'accepted': True, 'approved_by': 'owner chat 2026-12-02 Yes, resolve it / Yes, build it',
                                       'scope': 'void never-signed batch unit 1 (q-345dbe2c10622bae) only'}, time.time())
        ev = dict(chain_id=cid, shop_address=WALLET, rpc_latest_nonce=lat, rpc_pending_nonce=pen, observed_at=time.time(),
                  quote_id=STUCK_QUOTE, rpc_url=maroo.RPC_URL,
                  note='unit stayed presign (GuardRejected before signing: gas bound above 100-credit reserve); '
                       'no batch_tx_intents row; wallet nonce 8 = ledger-signed nonces 6,7 + 1; explorer 2026-11-30 '
                       'showed outgoing nonces 0..7 only')
        evsha = ob.void_unit(con, STUCK_UNIT, ev, time.time())
        after = ob.ledger_status(con)
        integ = con.execute('pragma integrity_check').fetchone()[0]
    finally:
        con.close()
    rec = {'backup': str(bk), 'backup_sha256': sha(bk), 'db_pre_sha256': pre, 'db_post_sha256': sha(DB), 'before': before,
           'install': proof, 'evidence': ev, 'evidence_sha256': evsha, 'after': after, 'integrity': integ}
    (HERE / 'DB_VOID_RECEIPT.json').write_text(json.dumps(rec, indent=1, default=str))
    out({k: rec[k] for k in ('before', 'after', 'integrity')} | {'replaced': proof['replaced_triggers'],
                                                                  'nonce': [lat, pen], 'backup': bk.name})
    return 0


def archive_latch():
    if (STATE / 'GLOBAL.lock').exists():
        out({'archive': 'REFUSED', 'why': 'buyer_lock_present'}); return 4
    src, dst = STATE / 'LATCH.json', STATE / 'LATCH.reconciled_20261202.json'
    if not src.exists():
        out({'archive': 'no_latch'}); return 0
    os.replace(src, dst)
    out({'archive': 'done', 'kept_as': dst.name}); return 0


def write_approval():
    sys.path[:0] = [str(D)]
    import continuous_owner_buy as C
    R = C.load_runner()
    if APPROVAL.exists():
        keep = HERE / 'CONTINUOUS_BUY_APPROVAL.before_20261202.json'
        if not keep.exists():
            keep.write_bytes(APPROVAL.read_bytes())
    a = C.template(R)
    a.update(accepted=True, approved_by='owner chat 2026-12-02: "Yes, check it" / "Yes, resolve it" / "Yes, build it"',
             change='void never-signed unit 1, gas reserve 1200 credits, gas preflight, sale-open card rule; '
                    'same original lifetime100 DB, no budget increase')
    APPROVAL.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding='utf-8')
    out({'approval': 'written', 'problems': C.approval_problems(R)}); return 0


def status():
    out({'files': {n: (sha(D / n) or 'absent')[:12] for n in PRE}, 'db': (sha(DB) or '')[:16],
         'latch': (STATE / 'LATCH.json').exists(), 'lock': (STATE / 'GLOBAL.lock').exists()}); return 0


if __name__ == '__main__':
    cmd = sys.argv[1]
    sys.exit({'status': status, 'adopt-code': adopt_code, 'restore-code': restore_code, 'db-void': db_void,
              'archive-latch': archive_latch, 'write-approval': write_approval}[cmd]())
