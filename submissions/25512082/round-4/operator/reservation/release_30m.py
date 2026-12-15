"""Release stale signed reservations (generalised from /tmp/qs-release-rice-dec3.py, the 12/03 verified procedure).
Usage: python3 release_stale.py [--apply]   (default: dry run, no file changes)
Per unit, all must hold or the unit is skipped:
  issued > 30 min ago; no ledger settle/expire for the unit; no inbound wallet tx carrying any digest of any
  JWT ever issued for the unit; no open market order of the named buyer in the last 600 s (official order TTL);
  unit still in certified inventory and > 1 h before expiry; not blocked / no payment alerts.
Release = backup, remove offers.json key, move entry to state['released'] (reservation_safety watch keeps
scanning those digests and blocks + delists the unit if a late payment appears), relist quantity 1 at the
current certified grade and the existing public price.
"""
import base64, datetime, glob, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from runpy import run_path

APPLY = '--apply' in sys.argv
ops = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
os.chdir(ops); sys.path.insert(0, str(ops / 'runtime/v5.2'))
import market_kit as mk

UNITS = {u: (b, 'unpaid-30min (user 12/11 06:5x: 30분 미입금 즉시 취소)') for u, b in (a.split('=', 1) for a in sys.argv[1:] if '=' in a)}
M = 'https://market.ourolabs.ai'
m = mk.Market(M, Path('/home/user/.ax-round4-owner').read_text().strip())
pub = lambda p: m.c.get(M + p, timeout=15, headers={'User-Agent': 'Mozilla/5.0'}).raise_for_status().json()
shop = next(x for x in pub('/api/shops')['shops'] if x['name'] == 'quick_shelf')
key = mk.load_key(Path('shop_wallet.key'))
assert key.address.lower() == shop['pubkey'].lower()
m.join('shop', 'quick_shelf', key, shop['url'], tries=1)
api = run_path('tools/reservation_safety/logic.py')

# every JWT ever issued for these units, from all logs
pat = re.compile(r'eyJhbGciOiJFSVAxOTEiLCJ0eXAiOiJKV1QifQ\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
issued = {u: {} for u in UNITS}
for f in ['logs/react.jsonl', 'logs/talk.jsonl', 'logs/app.jsonl', 'logs/agent-kit.log', 'checkout-vault.jsonl']:   # v20 결제서 보관함 포함
    for j in set(pat.findall(Path(f).read_text(errors='ignore'))):
        z = mk.jwt_payload(j, shop['pubkey'])
        if z and z.get('unit') in issued:
            issued[z['unit']]['0x' + hashlib.sha256(j.encode()).hexdigest()] = z['price']

# all inbound wallet transfers
raw, params = set(), ''
base = f"https://explorer-testnet.maroo.io/blockscout/api/v2/addresses/{shop['pubkey']}/transactions?filter=to"
while True:
    d = json.loads(subprocess.run(['curl', '-s', '-m', '20', '-A', 'Mozilla/5.0', base + params], capture_output=True, text=True).stdout)
    raw |= {(x.get('raw_input') or '').lower() for x in d['items']}
    n = d.get('next_page_params')
    if not n: break
    params = '&' + '&'.join(f'{k}={v}' for k, v in n.items())

# recent ledger: orders of the named buyers in the last 600 s, unit events since 12/05
tip, recent_orders, unit_events = 89000, set(), set()
while True:
    p = pub(f'/api/ledger?after={tip}')
    for e in p:
        d = e['data']
        if e['kind'] == 'order' and time.time() - e['ts'] < 600: recent_orders.add(d.get('buyer'))
        if d.get('unit') in UNITS or set(d.get('units') or []) & set(UNITS): unit_events.add(d.get('unit') or tuple(d.get('units')))
    if p: tip = p[-1]['seq']
    if len(p) < 500: break

inv = {x['unit']: x for x in m.call('GET', '/api/inventory', 'shop').raise_for_status().json()['units']}
now = int(time.time())
stamp = datetime.datetime.now().strftime('%m%d-%H%M%S')
results = []
with api['reservation_lock']():
    s = api['journal'](); offers = api['read_json']('offers.json', {})
    card = {p['unit']: p for p in api['read_json']('card.json')['products']}
    plan = []
    for u, (buyer, disp) in UNITS.items():
        e = s['units'].get(u); why = []
        if not e: why.append('not an active reservation')
        else:
            t0 = e.get('issued_at') or offers.get(u) or e.get('started') or now
            if now < t0 + 1800: why.append('issued < 30 min ago')
            if e.get('buyer') != buyer: why.append(f"buyer mismatch {e.get('buyer')}")
        if u in s.get('blocked', {}) or u in s['dirty']: why.append('blocked or pending card change')
        if any(k.endswith(':' + u) for k in s['alerts'] if k.startswith(('payment:', 'settle:', 'released-payment:', 'conflict:'))): why.append('payment/settle alert')
        if (s.get('events') or {}).get(u) or u in unit_events: why.append('ledger event exists')
        if not issued[u]: why.append('no issued JWT found')
        if any(h in raw for h in issued[u]): why.append('inbound tx carries a checkout digest')
        if buyer and buyer in recent_orders: why.append('buyer has an open order now')
        row = inv.get(u)
        if not row or (row.get('expires_at') and now > row['expires_at'] - 3600): why.append('not sellable in certified inventory')
        c = card.get(u)
        if not c: why.append('no card row')
        results.append({'unit': u, 'buyer': buyer, 'disposition': disp, 'jwts': len(issued[u]),
                        'grade_now': row and row['grade'], 'price': c and c['price'], 'cost': row and row['cost'],
                        'release': not why, 'reasons': why})
        if not why: plan.append((u, e, row, c, buyer, disp))
    if APPLY and plan:
        bk = Path(f'/home/user/ax-round4-backup/release-stale-{stamp}'); bk.mkdir()
        for f in ('reservation-state.json', 'offers.json', 'card.json'): shutil.copy2(f, bk / f)
        for u, e, row, c, buyer, disp in plan:
            offers.pop(u, None)
            s.setdefault('released', {})[u] = {'phase': e['phase'], 'started': e.get('started') or e.get('issued_at'),
                'price': e.get('price'), 'digests': sorted(issued[u]), 'payee': shop['pubkey'], 'disposition': disp,
                'buyer': buyer, 'released_at': now, 'ledger_tip': tip, 'prices_by_digest': issued[u]}
            del s['units'][u]
            for k in list(s['alerts']):
                if k == 'late:' + u: s['alerts'].pop(k)
            s.get('notified', {}).pop('late:' + u, None)
            listing = dict(c); listing.update(quantity=1, grade=row['grade'], purchase_method='구매 확정 후 결제서' + (
                f" · 소비기한 {datetime.datetime.fromtimestamp(row['expires_at']):%m/%d %H:%M} KST" if row.get('expires_at') else ''))
            s['dirty'][u] = {'quantity': 1, 'listing': listing, 'grade': row['grade']}
        api['atomic_json']('offers.json', offers)
        api['atomic_json']('reservation-state.json', s)
        for u, *_ in plan: api['project'](s, u)
        print('backup', bk)
print(json.dumps({'apply': APPLY, 'ledger_tip': tip, 'inbound_tx': len(raw), 'results': results}, ensure_ascii=False, indent=1))
