"""Void the never-signed batch unit 5 (G11a4a7fe, q-2fecb206e0328115; window r4_1796193926 15:44 KST,
pay_outcome_UNKNOWN:RuntimeError raised inside maroo.pay BEFORE the batch signer: no batch_tx_intents row, unit stayed
presign). Uses the installed evidence-bound void (owner_batch.void_unit): fresh official RPC latest == pending ==
highest ledger-signed nonce + 1. sqlite backup first. Then archives the latch under a unique name."""
import hashlib, json, os, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
DB = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
STATE = D / 'CONTINUOUS_BUY_STATE'
WALLET = '0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'
UNIT, QUOTE = 5, 'q-2fecb206e0328115'
sys.path[:0] = [str(D)]
sys.path.append(str(KIT))
import maroo            # noqa: E402
import owner_batch as ob  # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


if (STATE / 'GLOBAL.lock').exists():
    print(json.dumps({'void': 'REFUSED', 'why': 'buyer_lock_present'})); sys.exit(4)
bk = HERE / ('ledger_backup_void5_%d.sqlite3' % int(time.time()))
src = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True); dst = sqlite3.connect(str(bk)); src.backup(dst); src.close(); dst.close()
lat = int(maroo.rpc('eth_getTransactionCount', WALLET, 'latest'), 16)
pen = int(maroo.rpc('eth_getTransactionCount', WALLET, 'pending'), 16)
cid = int(maroo.rpc('eth_chainId'), 16)
con = ob.connect(DB)
try:
    before = ob.ledger_status(con)
    ev = dict(chain_id=cid, shop_address=WALLET, rpc_latest_nonce=lat, rpc_pending_nonce=pen, observed_at=time.time(),
              quote_id=QUOTE, rpc_url=maroo.RPC_URL,
              note='unit stayed presign: maroo.pay raised RuntimeError (rpc error) before the batch signer; no '
                   'batch_tx_intents row; wallet nonce = ledger-signed max 10 + 1; balance unchanged 4950.778593; '
                   'eth_estimateGas on the same binding succeeds later (transient)')
    evsha = ob.void_unit(con, UNIT, ev, time.time())
    after = ob.ledger_status(con)
    integ = con.execute('pragma integrity_check').fetchone()[0]
finally:
    con.close()
rec = {'approved_by': 'owner chat 2026-12-02 "더 살거 있으면 더 사자" / "Yes, reprice"', 'backup': str(bk),
       'backup_sha256': sha(bk), 'db_post_sha256': sha(DB), 'before': before, 'evidence': ev, 'evidence_sha256': evsha,
       'after': after, 'integrity': integ}
(HERE / 'DB_VOID5_RECEIPT.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
latch, keep = STATE / 'LATCH.json', STATE / 'LATCH.reconciled_20261202d_void5.json'
archived = None
if latch.exists() and not keep.exists() and after['unresolved'] == 0:
    os.replace(latch, keep); archived = keep.name
print(json.dumps({'before': before, 'after': after, 'integrity': integ, 'nonce': [lat, pen], 'latch_archived_as': archived}))
