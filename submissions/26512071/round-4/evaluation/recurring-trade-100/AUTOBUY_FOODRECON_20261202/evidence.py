"""Read-only evidence for reconciling batch unit 3 (G fb75cab6 돼지갈비, q-57768e7c911a83cc): official RPC receipt + tx,
shop inventory through the owned actor RPC. Writes OUT json. No signing, no payment, no secrets printed."""
import json, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
DB = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
WALLET = '0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'
UNIT = 3
sys.path[:0] = [str(D)]
sys.path.append(str(KIT))
import maroo      # noqa: E402
import batch_cli  # noqa: E402

con = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
signed, = con.execute('select signed_hash from batch_units where id = ?', (UNIT,)).fetchone()
facts = json.loads(con.execute('select facts from batch_outcomes where intent_id = ?', (UNIT,)).fetchone()[0])
con.close()
r = maroo.rpc('eth_getTransactionReceipt', signed)
t = maroo.rpc('eth_getTransactionByHash', signed)
code, inv = batch_cli._rpc('GET', 'inventory')
units = {u.get('unit'): u for u in (inv.get('units') or []) if isinstance(u, dict)} if code == 200 else {}
iu = units.get(facts['unit'])
if not (r and t and iu):
    print(json.dumps({'evidence': 'INCOMPLETE', 'receipt': bool(r), 'tx': bool(t), 'inventory_http': code,
                      'unit_in_inventory': bool(iu)})); sys.exit(3)
ev = dict(chain_id=int(maroo.rpc('eth_chainId'), 16), shop_address=WALLET, tx_hash=signed,
          receipt_status=int(r['status'], 16), block_number=int(r['blockNumber'], 16), tx_nonce=int(t['nonce'], 16),
          tx_from=t['from'], tx_value_wei=str(int(t['value'], 16)), inventory_unit=iu['unit'], inventory_sku=iu['sku'],
          observed_at=time.time(), rpc_url=maroo.RPC_URL,
          cause='confirmed_facts_mismatch: market food certificate grade is null (grade derived from expires_at, '
                'official market_kit.check_accept); local hold_cert_problem required a string grade',
          note='window r4_1796181873 12:22 KST; market confirm returned the unit; outcome row stays unknown (append-only)')
out = Path(sys.argv[1])
out.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({'evidence': str(out), 'receipt_status': ev['receipt_status'], 'nonce': ev['tx_nonce'],
                  'value_tOKRW': int(ev['tx_value_wei']) / 1e18, 'unit': ev['inventory_unit']}, ensure_ascii=False))
