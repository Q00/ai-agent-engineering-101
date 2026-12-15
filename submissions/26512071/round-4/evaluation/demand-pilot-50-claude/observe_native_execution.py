"""Bounded read-only Windows filesystem observer; never quotes, signs or pays."""
import argparse, ctypes, datetime, json, pathlib, sqlite3, time
from ctypes import wintypes
ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
TARGET = 'Ge7c7a1f6'
OUT = HERE / 'NATIVE_EXECUTION_OBSERVER.json'

def snapshot():
    result = {'at': time.time(), 'target': TARGET}
    p = ROOT / 'demand_supply_records' / ('demand_supply_intent_' + TARGET + '.json')
    if p.exists():
        try:
            x = json.loads(p.read_text(encoding='utf-8'))
            result['supplier'] = {k: x.get(k) for k in ('state', 'sku', 'qty', 'quote_id', 'tx_hash', 'tx')}
        except (OSError, ValueError) as e:
            result['supplier_error'] = type(e).__name__
    db = ROOT / '.kit/demand_led_small_lot_50_v1.sqlite3'
    try:
        with sqlite3.connect('file:' + db.as_posix() + '?mode=ro', uri=True, timeout=1) as c:
            c.row_factory = sqlite3.Row
            result['intents'] = [dict(x) for x in c.execute('select id,sku,status,total_wei,signed_hash from intents')]
            result['outcomes'] = [dict(x) for x in c.execute('select intent_id,status,tx_hash from outcomes')]
    except sqlite3.Error as e:
        result['ledger_error'] = type(e).__name__
    try:
        card = json.loads((ROOT / 'card.json').read_text(encoding='utf-8'))
        result['local_products'] = [x for x in card.get('products', []) if x.get('sku') == TARGET]
    except (OSError, ValueError) as e:
        result['card_error'] = type(e).__name__
    return result

def confirmed(s):
    rows = {x['id']: x for x in s.get('intents', []) if x['sku'] == TARGET}
    paid = any(x['intent_id'] in rows and x['status'] == 'confirmed'
               and x['tx_hash'] == rows[x['intent_id']]['signed_hash'] for x in s.get('outcomes', []))
    return paid and s.get('supplier', {}).get('state') == 'SETTLED' and any(
        x.get('price') == 20000 and x.get('stock', 0) > 0 for x in s.get('local_products', []))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--probe', action='store_true'); ap.add_argument('--seconds', type=int, default=1200)
    a = ap.parse_args()
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.FindFirstChangeNotificationW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL, wintypes.DWORD]
    k.FindFirstChangeNotificationW.restype = wintypes.HANDLE
    k.FindNextChangeNotification.argtypes = [wintypes.HANDLE]; k.FindNextChangeNotification.restype = wintypes.BOOL
    k.FindCloseChangeNotification.argtypes = [wintypes.HANDLE]; k.FindCloseChangeNotification.restype = wintypes.BOOL
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]; k.WaitForSingleObject.restype = wintypes.DWORD
    h = k.FindFirstChangeNotificationW(str(ROOT), True, 0x1 | 0x2 | 0x10)
    if h in (None, ctypes.c_void_p(-1).value): raise ctypes.WinError(ctypes.get_last_error())
    deadline = time.monotonic() + min(max(a.seconds, 1), 1800)
    try:
        if a.probe:
            s = snapshot(); print(json.dumps({'probe': True, 'watch_created': True, 'snapshot_read': 'ledger_error' not in s})); return
        while True:
            s = snapshot()
            if confirmed(s):
                s['observer_status'] = 'CONFIRMED_AND_LOCAL_CARD_PUBLISHED'; break
            left = deadline - time.monotonic()
            if left <= 0:
                s['observer_status'] = 'DEADLINE_WITHOUT_CONFIRMED_AND_PUBLISHED'; break
            code = k.WaitForSingleObject(h, min(int(left * 1000) + 1, 0xfffffffe))
            if code == 258: continue
            if code != 0: raise ctypes.WinError(ctypes.get_last_error())
            if not k.FindNextChangeNotification(h): raise ctypes.WinError(ctypes.get_last_error())
        OUT.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'observer_status': s['observer_status'], 'receipt': str(OUT), 'external_readback_required': True}))
    finally:
        k.FindCloseChangeNotification(h)
if __name__ == '__main__': main()
