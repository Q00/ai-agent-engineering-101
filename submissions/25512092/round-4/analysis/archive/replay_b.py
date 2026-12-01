"""Replay 48h customer messages through shop_handler ref vs draft on an inventory rebuilt from the 14:16 stock output."""
import json, sys, os, time, re, importlib.util, collections, glob, math
R4, WD = sys.argv[1], sys.argv[2]
os.chdir(WD)
def load(p, n):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
A = load(R4 + '/app/ref/shop_handler/logic.py', 'A'); B = load(R4 + '/analysis/draft_ref/shop_handler/logic.py', 'B')
cat = {c['sku']: c for c in json.load(open(R4 + '/analysis/data/live_catalog.json', encoding='utf-8'))}
NOW = time.time()
stock = open(sys.argv[3], encoding='utf-8').read()
us = []; sec = None
for l in stock.splitlines():
    if l.startswith('[임박]'): sec = 'hot'; continue
    if l.startswith('[일반]'): sec = 'norm'; continue
    f = l.split('|')
    if len(f) < 6 or f[0] not in cat: continue
    sku, g, n = f[0], f[2], int(f[3])
    sh = cat[sku].get('shelf_hours') or 720
    if sec == 'hot':
        h = float(f[4]); cost = int(f[5]) / .4
    else:
        h = {'A': .85, 'B': .6, 'C': .3}[g] * sh if sh > 100 else 30; cost = (int(f[4]) * .99 - 210) / 1.1
    if sku == 'G0467ce40' and g == 'C': h = 36
    for i in range(n):
        us.append(dict(unit=f'u{sku}{g}{sec}{i}', sku=sku, name=cat[sku]['name'], category=cat[sku]['category'], grade=g, cost=round(cost), list_price=cat[sku]['list_price'], expires_at=NOW + h * 3600))
# rice A/B from the 14:33 stock
for g, n, fl in (('B', 30, 18876), ('A', 11, 19135)):
    for i in range(n):
        us.append(dict(unit=f'uR{g}{i}', sku='G0467ce40', name=cat['G0467ce40']['name'], category=cat['G0467ce40']['category'], grade=g, cost=round((fl * .99 - 210) / 1.1) - 2000, list_price=22900, expires_at=NOW + 500 * 3600))
M = json.load(open(R4 + '/analysis/data/market_median.json'))
M['C:G0467ce40'] = [13960, 10]
class K:
    testing = True; name = 'choo-chu'; shop_url = 'x'; market = 'x'
    sign_jwt = staticmethod(lambda p, e: 'jwt-' + p['item'] + '-' + str(p['price']))
recs = [json.loads(l) for l in open(R4 + '/ledger.jsonl', encoding='utf-8') if l.strip()]
recs = [r for r in recs if (r.get('ts') or 0) >= NOW - 48 * 3600]
def go(L, r, i):
    for f in ('test_state.json', 'test_ledger.jsonl'):
        if os.path.exists(f): os.remove(f)
    o = L.run({'text': r['text'], 'claimed_from': 'c%d' % i, '_inventory': us, '_med': M}, K())
    why = json.loads(open('test_ledger.jsonl', encoding='utf-8').read().splitlines()[-1])['result']
    return why, (o.get('reply') or '')[:70]
ch = collections.Counter(); rows = []
for i, r in enumerate(recs):
    a, b = go(A, r, i), go(B, r, i)
    ch[(a[0], b[0])] += 1
    if a != b: rows.append((a, b, r['text'][:90].replace('\n', ' ')))
print('messages', len(recs), 'inventory units', len(us))
print('ref -> draft:', dict(ch))
for a, b, t in rows: print('\n*', t, '\n  ref  :', a, '\n  draft:', b)
