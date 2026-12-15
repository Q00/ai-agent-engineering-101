"""ROLLING_SALE round 11 (owner chat 2026-12-02 "실제 가스비로"): a held unit's floor uses the gas fee ACTUALLY paid
(official receipt gasUsed x effectiveGasPrice, ~851 credits) instead of the signed reservation (gas limit x max fee,
~1,021). Source: .kit/rolling_private/gas_receipts.json, written by the renewer (Parent role) from the official Maroo RPC
for ledger-signed tx hashes only (status 1, from == shop wallet, hash == ledger signed_hash). Every consumer accepts an
entry only if fee == gas_used * effective_gas_price and 0 < fee <= the signed reservation; otherwise it falls back to the
reservation (never lower than what the chain says was paid). Same helper, inlined, in sale_service.held_terms,
rolling.held_offers and rolling_select.held_floor (they must agree). Stock units without a ledger tx: GAS_FALLBACK 1022 ->
852 (all 8 signed purchases paid 851.1-851.2 credits at the fixed 9000 gwei). Patches STAGED copies + renew_r11.py."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
PRE = {SALE / 'sale_service.py': '6ad6e965bcc8768e', HERE / 'rolling.py': '6f953fc245a251b1',
       HERE / 'rolling_select.py': 'b147a2d5aa687a78', W / 'renew.py': '7686442f722eb2cb'}
for p, h in PRE.items():
    assert hashlib.sha256(p.read_bytes()).hexdigest().startswith(h), p
(HERE / 'preserved_r10').mkdir(exist_ok=True)
for p in PRE:
    shutil.copyfile(p, HERE / 'preserved_r10' / p.name)
for n in ('sale_service.py', 'rolling.py', 'rolling_select.py'):
    shutil.copyfile(SALE / n if n == 'sale_service.py' else HERE / n, HERE / 'staged' / n)
shutil.copyfile(W / 'renew.py', W / 'renew_r11.py')

HELPER = '''

GAS_RECEIPTS = '.kit/rolling_private/gas_receipts.json'


def actual_gas_credits(root, signed_hash, value_wei, total_wei):
    """r11 (owner chat "실제 가스비로"): gas actually paid (official receipt) in credits, else the signed reservation."""
    reserved_wei = int(total_wei) - int(value_wei)
    reserved = -(-reserved_wei // (10 ** 15))
    try:
        rec = json.loads((Path(root) / GAS_RECEIPTS).read_text(encoding='utf-8'))[str(signed_hash).lower()]
        fee, used, price = rec['fee_wei'], rec['gas_used'], rec['effective_gas_price']
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return reserved
    if (type(fee) is int and type(used) is int and type(price) is int and rec.get('status') == 1
            and fee == used * price and 0 < fee <= reserved_wei):
        return -(-fee // (10 ** 15))
    return reserved
'''

patch(HERE / 'staged' / 'sale_service.py', [
("""def offer_name(v):
""", HELPER.lstrip('\n') + """

def offer_name(v):
"""),
("""    gas = -(-(int(tx[1]) - int(tx[0])) // (10 ** 15))
    if not (unit_id == src['unit_id'] and rsku == dsku == v['sku'] and status == 'signed' and signed
""", """    gas = actual_gas_credits(root, signed, tx[0], tx[1])              # r11: actual receipt fee when verified
    if not (unit_id == src['unit_id'] and rsku == dsku == v['sku'] and status == 'signed' and signed
"""),
])

patch(HERE / 'staged' / 'rolling.py', [
("""def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
""", HELPER.lstrip('\n') + """

def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
"""),
("""            "select r.id, r.unit_id, r.sku, r.facts, u.credits, d.decision, d.raw_sha256, t.value, t.total_wei "
""", """            "select r.id, r.unit_id, r.sku, r.facts, u.credits, d.decision, d.raw_sha256, t.value, t.total_wei, t.signed_hash "
"""),
("""    for rid, uid, sku, facts, credits, decision, raw_sha, value, total in rows:
""", """    for rid, uid, sku, facts, credits, decision, raw_sha, value, total, signed_hash in rows:
"""),
("""        gas = -(-(int(total) - int(value)) // (10 ** 15))
        goods = u.get('cost')""", """        gas = actual_gas_credits(root, signed_hash, value, total)      # r11: actual receipt fee when verified
        goods = u.get('cost')"""),
])

patch(HERE / 'staged' / 'rolling_select.py', [
("""GAS_FALLBACK = 1022
""", """GAS_FALLBACK = 852     # r11 (owner chat "실제 가스비로"): all 8 signed purchases paid 851.1-851.2 credits (9000 gwei)
"""),
("""def held_floor(root, u):
""", HELPER.lstrip('\n') + """

def held_floor(root, u):
"""),
("""        rows = con.execute("select r.facts, t.value, t.total_wei from batch_hold_receipts r join batch_tx_intents t "
                           "on t.unit_id = r.unit_id and t.status = 'signed'").fetchall()
    finally:
        con.close()
    m = [(int(v), int(t)) for f, v, t in rows if json.loads(f).get('unit') == u['unit']]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = -(-(m[0][1] - m[0][0]) // (10 ** 15))
""", """        rows = con.execute("select r.facts, t.value, t.total_wei, t.signed_hash from batch_hold_receipts r join batch_tx_intents t "
                           "on t.unit_id = r.unit_id and t.status = 'signed'").fetchall()
    finally:
        con.close()
    m = [(int(v), int(t), h) for f, v, t, h in rows if json.loads(f).get('unit') == u['unit']]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = actual_gas_credits(root, m[0][2], m[0][0], m[0][1])           # r11: actual receipt fee when verified
"""),
])

patch(W / 'renew_r11.py', [
("""def main(argv):
    cmd = argv[0]
""", """WALLET = '0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'


def refresh_gas_receipts():
    \"\"\"r11 (owner chat "실제 가스비로"): official receipts of ledger-signed purchase txs -> gas_receipts.json (atomic).
    Only missing hashes are fetched; an entry is written only for status 1, from == shop wallet, hash == signed_hash.\"\"\"
    import sqlite3
    sys.path.append(str(ROOT.parents[2] / 'scripts' / 'round4'))
    import maroo
    p = ROOT / '.kit' / 'rolling_private' / 'gas_receipts.json'
    try:
        have = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        have = {}
    db = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    try:
        hashes = [h for (h,) in con.execute("select signed_hash from batch_tx_intents where status = 'signed' and signed_hash is not null")]
    finally:
        con.close()
    added = 0
    for h in hashes:
        k = str(h).lower()
        if k in have:
            continue
        try:
            r = maroo.rpc('eth_getTransactionReceipt', h)
            t = maroo.rpc('eth_getTransactionByHash', h)
        except Exception:
            continue
        if not (r and t and str(r.get('transactionHash', '')).lower() == k and int(r.get('status', '0x0'), 16) == 1
                and str(t.get('from', '')).lower() == WALLET.lower()):
            continue
        used, price = int(r['gasUsed'], 16), int(r.get('effectiveGasPrice') or t['gasPrice'], 16)
        have[k] = {'status': 1, 'gas_used': used, 'effective_gas_price': price, 'fee_wei': used * price,
                   'block': int(r['blockNumber'], 16), 'source': 'official maroo rpc receipt', 'at': time.time()}
        added += 1
    if added:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(p) + '.tmp'); tmp.write_text(json.dumps(have, indent=1), encoding='utf-8'); os.replace(tmp, p)
    return added


def main(argv):
    cmd = argv[0]
    if cmd in ('build', 'renew', 'gas-receipts'):
        try:
            n = refresh_gas_receipts()
        except Exception as e:
            n = 'error:' + type(e).__name__
        if cmd == 'gas-receipts':
            print(json.dumps({'gas_receipts_added': n})); return 0
"""),
])
for p in ('sale_service.py', 'rolling.py', 'rolling_select.py'):
    print(p, hashlib.sha256((HERE / 'staged' / p).read_bytes()).hexdigest()[:16])
print('renew_r11.py', hashlib.sha256((W / 'renew_r11.py').read_bytes()).hexdigest()[:16])
