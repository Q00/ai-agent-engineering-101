import json, re, collections, datetime as D, urllib.request, sys, time
R = sys.argv[1]
KST = D.timezone(D.timedelta(hours=9))
T0 = D.datetime(2026, 11, 25, 0, tzinfo=KST).timestamp()
T1 = D.datetime(2026, 11, 25, 23, 55, tzinfo=KST).timestamp()
NOW = time.time()
hm = lambda t: D.datetime.fromtimestamp(t, KST).strftime('%m/%d %H:%M')
cat = {c['sku']: c for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
L = []
for f in ('ledger-20261125.jsonl', 'ledger-20261126.jsonl'):
    L += [json.loads(l) for l in open(R + '/analysis/data/' + f, encoding='utf-8')]
seen = set(); L2 = []
for e in L:
    if e['seq'] in seen: continue
    seen.add(e['seq']); L2.append(e)
L = sorted(L2, key=lambda e: e['seq'])
print('ledger last', hm(L[-1]['ts']), 'now', hm(NOW))
url2 = {}; unit_shop, unit_sku, unit_sup, sup_cost = {}, {}, {}, {}
for e in L:
    d = e['data']
    if e['kind'] == 'join' and d.get('role') == 'shop' and d.get('url'): url2[d['url']] = d['name']
    if e['kind'] == 'supply':
        for u in d['units']:
            unit_shop[u] = d['shop']; unit_sku[u] = d['sku']; unit_sup[u] = e['ts']; sup_cost[u] = d['total'] / max(1, d['qty'])
shop_of = lambda d: unit_shop.get(d.get('unit')) or url2.get(d.get('shop')) or d.get('shop')
S = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle']
ours = [(t, d) for t, d in S if shop_of(d) == 'choo-chu']
print('\n## 1 sales')
for lab, a, b in (('after', T1, NOW + 1), ('prev 0-2355', T0, T1)):
    x = [(t, d) for t, d in ours if a <= t < b]
    hrs = (min(b, NOW) - a) / 3600
    print(lab, len(x), 'amount', sum(d['amount'] for t, d in x), 'net', sum(d['amount'] - d.get('shop_fee', 0) for t, d in x), 'per h', round(len(x) / hrs, 2), 'hrs', round(hrs, 1))
    print('  grades', collections.Counter(d['grade'] for t, d in x), 'items', collections.Counter(d['name'][:20] for t, d in x).most_common())
for t, d in ours:
    if t >= T1:
        print(' ', hm(t), d['buyer'], d['sku'], d['name'][:30], d['grade'], d['amount'], 'fee', d.get('shop_fee'), 'exp_h', round((d['expires_at'] - t) / 3600, 1), 'cost', int(sup_cost.get(d['unit'], 0)))
print('hourly after', sorted(collections.Counter(D.datetime.fromtimestamp(t, KST).hour for t, d in ours if t >= T1).items()))
print('\n## 2 funnel')
LL = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
x = [r for r in LL if r.get('ts', 0) >= T1]
print('results', collections.Counter(r.get('result') for r in x))
iss = [r for r in x if r.get('result') == 'checkout_issued']
sold = {d['unit']: (t, d) for t, d in ours}
conv = [r for r in iss if r.get('unit') in sold and sold[r['unit']][0] >= r['ts'] and sold[r['unit']][1]['buyer'] == r['customer_key']]
cust = {r['customer_key'] for r in iss}
print('issued', len(iss), 'customers', len(cust), 'converted checkouts', len(conv), 'conv customers', len({r['customer_key'] for r in conv}))
iss_units = {(r.get('unit'), r.get('customer_key') or r.get('customer')) for r in LL if r.get('result') == 'checkout_issued'}
for t, d in ours:
    if t >= T1: print('  settle', hm(t), d['buyer'], d['amount'], 'via handler' if (d['unit'], d['buyer']) in iss_units else 'NOT via handler')
print('-- all handler rows after T1')
for r in x:
    print(' ', hm(r['ts']), r.get('result'), r.get('customer_key'), r.get('sku'), r.get('price'), '|', (r.get('text') or '')[:170].replace('\n', ' '))
print('\n## 3 new 3 skus / 4 fresh')
inv = [json.loads(l) for l in open(R + '/analysis/data/inventory-20261126.jsonl', encoding='utf-8')]
inv25 = [json.loads(l) for l in open(R + '/analysis/data/inventory-20261125.jsonl', encoding='utf-8')]
last = inv[-1]
allinv = inv25 + inv
first = min(allinv, key=lambda r: abs(r['ts'] - T1))
exps = [(e['ts'], e['data']) for e in L if e['kind'] == 'expire' and e['data']['shop'] == 'choo-chu']
G = {'Ge27b5835': '앞다리살', 'G132d1e4e': '새우젓', 'G08cbcee7': '드립백', 'G1f5bc355': '쌈채소', 'G36ca7485': '사과', 'G42d033fd': '부추', 'G35745411': '시금치'}
for s, nm in G.items():
    for lab, a, b in (('after', T1, NOW + 1), ('prev', T0, T1)):
        so = [(t, d) for t, d in ours if d['sku'] == s and a <= t < b]
        ex = sum(sum(1 for k in d['skus'] if k == s) for t, d in exps if a <= t < b)
        exc = sum(sup_cost.get(u, 0) for t, d in exps if a <= t < b for u, k in zip(d['units'], d['skus']) if k == s)
        print(f'  {nm} {lab}: sold {len(so)} amt {sum(d["amount"] for t,d in so)} prices {[d["amount"] for t,d in so]} expired {ex} cost {int(exc)}')
    print(f'    stock {hm(first["ts"])} {first["skus"].get(s,0)} -> now {last["skus"].get(s,0)}')
sup_ours = [(e['ts'], e['data']) for e in L if e['kind'] == 'supply' and e['data']['shop'] == 'choo-chu' and e['ts'] >= T1]
for t, d in sup_ours: print('  supply', hm(t), d['sku'], d['qty'], d['total'], {k: v for k, v in d.items() if k not in ('units',)})
print('\n## 5 wallet')
print(' first', hm(first['ts']), first.get('balance_credits'), 'last', hm(last['ts']), last.get('balance_credits'))
bals = [(hm(r['ts']), r['balance_credits']) for r in allinv if r['ts'] >= first['ts']]
prev = bals[0][1]
for t, b in bals:
    if b != prev: print('   ', t, b, b - prev); prev = b
body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': ['0x943805646864aa174e90c330b795019b16E1D262', 'latest']}).encode()
req = urllib.request.Request('https://rpc-testnet.maroo.io', data=body, headers={'content-type': 'application/json', 'user-agent': 'Mozilla/5.0'})
bal = int(json.load(urllib.request.urlopen(req, timeout=30))['result'], 16)
print(' balance now credits', bal // 10**15)
print('\n## 6 stock')
print(' units now', last['units'], 'at', hm(last['ts']))
ea = [(t, d) for t, d in exps if t >= T1]
print(' expired after', sum(len(d['units']) for t, d in ea), 'cost', sum(d['cost'] for t, d in ea))
eb = collections.Counter()
for t, d in ea:
    for s in d['skus']: eb[cat.get(s, {}).get('name', s)[:20]] += 1
print(' by sku', eb.most_common())
print(' by hour', sorted(collections.Counter(D.datetime.fromtimestamp(t, KST).hour for t, d in ea for u in d['units']).items()))
held = [u for u, s in unit_shop.items() if s == 'choo-chu']
gone = {d.get('unit') for t, d in S}
for t, d in exps: gone |= set(d['units'])
live = [u for u in held if u not in gone]
print(' live by ledger', len(live))
RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
known = {}
for r in RX:
    o = str(r.get('observation', ''))
    for m in re.finditer(r'(u-[0-9a-f]{12})[^{}]{0,400}?expires_at\\?"?:\s*(\d{10})', o): known[m.group(1)] = int(m.group(2))
for t, d in S:
    if d.get('unit') and d.get('expires_at'): known[d['unit']] = d['expires_at']
Gm = [(0.25, .8, 1.0), (0.5, .45, .8), (0.25, .15, .45)]
cdf = lambda x: sum(w * min(1, max(0, (x - lo) / (hi - lo))) for w, lo, hi in Gm)
bysku = collections.defaultdict(list)
for u in live: bysku[unit_sku[u]].append(u)
EN = EC = 0; rows = []
for s, us in bysku.items():
    sh = cat.get(s, {}).get('shelf_hours')
    n = c = kn = 0; dead = 0
    for u in us:
        if u in known:
            kn += 1
            if known[u] <= NOW: dead += 1; continue
            p = 1.0 if known[u] <= NOW + 86400 else 0.0
        elif sh:
            a = (NOW - unit_sup[u]) / (sh * 3600); b = (NOW + 86400 - unit_sup[u]) / (sh * 3600)
            al = 1 - cdf(a)
            if al <= 0: dead += 1; continue
            p = (cdf(b) - cdf(a)) / al
        else: p = 0
        n += p; c += p * sup_cost[u]
    EN += n; EC += c
    rows.append((s, cat.get(s, {}).get('name', '?')[:22], cat.get(s, {}).get('shelf_hours'), len(us), kn, dead, round(n, 1), int(c), int(sum(sup_cost[u] for u in us) / len(us))))
for r in sorted(rows, key=lambda r: -r[3]): print(' ', r)
print(' expected 24h units', round(EN), 'cost', int(EC))
print('\n## 7 competition after')
c1 = collections.Counter(shop_of(d) for t, d in S if t >= T1); a1 = collections.Counter()
for t, d in S:
    if t >= T1: a1[shop_of(d)] += d.get('amount', 0)
rank = sorted(c1.items(), key=lambda x: -x[1])
for i, (s, n) in enumerate(rank[:6], 1): print(' ', i, s, n, a1[s])
print(' total', sum(c1.values()), 'shops', len(c1), 'our rank', [(i, n) for i, (s, n) in enumerate(rank, 1) if s == 'choo-chu'])
print('\n## 8 problems')
xa = [r for r in RX if r.get('ts', 0) >= T1]
print(' react actions', collections.Counter(r.get('action') for r in xa))
rep = [r for r in xa if r.get('action') == 'reply']
print(' replies', len(rep), 'non-sent', [(hm(r['ts']), str(r.get('observation'))[:120]) for r in rep if not str(r.get('observation', '')).startswith('sent')])
for r in xa:
    o = str(r.get('observation', ''))
    if re.search(r'error|Error|실패|failed|closed|expired|timeout|Timeout|만료된 메시지|not found', o[:500]) and r.get('action') not in ('app_owner_memo',):
        print('  ERR', hm(r['ts']), r.get('action'), o[:220])
for r in xa:
    if r.get('action') in ('forge_tool', 'set_intro', 'app_say', 'restock_list', 'stock', 'forum_post', 'fetch_url', 'app_clock'):
        print('  ACT', hm(r['ts']), r.get('action'), json.dumps(r.get('args'), ensure_ascii=False)[:200], '=>', str(r.get('observation'))[:200])
print(' sleeps', collections.Counter(r['args'].get('seconds') for r in xa if r.get('action') == 'sleep'))
