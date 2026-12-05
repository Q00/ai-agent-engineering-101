import json, re, collections, datetime as D, urllib.request, sys, time
R = sys.argv[1]
KST = D.timezone(D.timedelta(hours=9))
T0 = D.datetime(2026, 11, 25, 0, tzinfo=KST).timestamp()
T14 = D.datetime(2026, 11, 25, 14, tzinfo=KST).timestamp()
T16 = D.datetime(2026, 11, 25, 18, 25, tzinfo=KST).timestamp()
T18 = D.datetime(2026, 11, 25, 18, tzinfo=KST).timestamp()
TA = D.datetime(2026, 11, 25, 16, tzinfo=KST).timestamp()
NOW = time.time()
hm = lambda t: D.datetime.fromtimestamp(t, KST).strftime('%H:%M')
cat = {c['sku']: c for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
L = [json.loads(l) for l in open(R + '/analysis/data/ledger-20261125.jsonl', encoding='utf-8')]
print('ledger last', hm(L[-1]['ts']), 'now', hm(NOW))
url2 = {}
unit_shop, unit_sku, unit_sup = {}, {}, {}
sup_cost = {}
for e in L:
    d = e['data']
    if e['kind'] == 'join' and d.get('role') == 'shop' and d.get('url'):
        url2[d['url']] = d['name']
    if e['kind'] == 'supply':
        for u in d['units']:
            unit_shop[u] = d['shop']; unit_sku[u] = d['sku']; unit_sup[u] = e['ts']
            sup_cost[u] = d['total'] / max(1, d['qty'])
def shop_of(d):
    return unit_shop.get(d.get('unit')) or url2.get(d.get('shop')) or d.get('shop')
S = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle']
ours = [(t, d) for t, d in S if shop_of(d) == 'choo-chu']
print('\n## 1 sales')
for lab, t0 in (('since16', T16), ('today', T0)):
    x = [(t, d) for t, d in ours if t >= t0]
    print(lab, len(x), 'amount', sum(d['amount'] for t, d in x), 'net', sum(d['amount'] - d.get('shop_fee', 0) for t, d in x))
for t, d in ours:
    if t >= T0:
        print(' ', hm(t), d['buyer'], d['name'][:30], d['grade'], d['amount'], 'fee', d.get('shop_fee'), 'unit', d['unit'], 'exp_h', round((d['expires_at'] - t) / 3600, 1))
hr = collections.Counter(D.datetime.fromtimestamp(t, KST).hour for t, d in ours if t >= T0)
print('hourly', sorted(hr.items()))
# funnel
print('\n## 2 funnel')
LL = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
iss = [r for r in LL if r.get('result') == 'checkout_issued' and r.get('ts')]
for r in iss: r['customer_key'] = r.get('customer_key') or r.get('customer') or '?'
sold_units = {d['unit']: (t, d) for t, d in ours}
for lab, a, b in (('16-18', TA, T18), ('1825-', T16, NOW + 1)):
    x = [r for r in iss if a <= r['ts'] < b]
    cust = {r['customer_key'] for r in x}
    conv = [r for r in x if r.get('unit') in sold_units and sold_units[r['unit']][0] >= r['ts'] and sold_units[r['unit']][1]['buyer'] == r['customer_key']]
    settled_cust = {d['buyer'] for t, d in ours if a <= t < b}
    print(lab, 'issued', len(x), 'customers', len(cust), 'converted', len(conv), 'settled buyers', len(settled_cust), [ (r['customer_key'], r['price']) for r in conv])
    uc = collections.Counter(r.get('unit') for r in x)
    print('  same unit issued multiple times:', [(u, n) for u, n in uc.items() if n > 1])
    pairs = 0
    for i in range(1, len(x)):
        if x[i]['customer_key'] == x[i-1]['customer_key'] and x[i]['ts'] - x[i-1]['ts'] < 30:
            pairs += 1
    print('  back-to-back (<30s) re-issues same customer:', pairs)
# settles not via handler ledger
iss_units = {(r.get('unit'), r['customer_key']) for r in iss}
for t, d in ours:
    if t >= T14:
        print('  settle', hm(t), d['buyer'], d['amount'], 'via handler ledger' if (d['unit'], d['buyer']) in iss_units else 'NOT in ledger.jsonl')
# react
RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
for lab, a, b in (('16-1825', TA, T16), ('1825-', T16, NOW + 1)):
    x = [r for r in RX if a <= (r.get('ts') or 0) < b]
    c = collections.Counter(r.get('action') for r in x)
    rep = [r for r in x if r.get('action') == 'reply']
    print(lab, 'react actions', dict(c))
    print('  replies', len(rep), 'sent', sum(str(r.get('observation', '')).startswith('sent') for r in rep), 'non-sent', [str(r.get('observation'))[:80] for r in rep if not str(r.get('observation', '')).startswith('sent')])
    print('  replies w/ checkout data', sum('checkout' in json.dumps(r.get('args', {}).get('data') or {}) for r in rep))
q = [r for r in RX if r.get('action') == 'quote' and r['ts'] >= T16]
for r in q:
    print('  quote', hm(r['ts']), r['args'], str(r.get('observation'))[:160])
# errors
print('\n## 6 errors')
for r in RX:
    if r.get('ts', 0) >= T16:
        o = str(r.get('observation', ''))
        if re.search(r'error|Error|실패|failed|closed|expired|만료된 메시지|not found', o[:400]) and r.get('action') not in ('app_owner_memo', 'app_forge_spec', 'app_ref_code', 'forge_tool'):
            print(' ', hm(r['ts']), r.get('action'), o[:200])
sl = [(hm(r['ts']), r['args'].get('seconds')) for r in RX if r.get('action') == 'sleep' and r['ts'] >= T16]
print('sleeps since 16', sl)
# wallet
print('\n## 3 wallet')
inv = [json.loads(l) for l in open(R + '/analysis/data/inventory-20261125.jsonl', encoding='utf-8')]
for row in inv:
    if row['ts'] >= T16 - 900:
        print(' ', hm(row['ts']), row.get('balance_credits'), 'units', row.get('units'), 'settles', row.get('settles'))
body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': ['0x943805646864aa174e90c330b795019b16E1D262', 'latest']}).encode()
req = urllib.request.Request('https://rpc-testnet.maroo.io', data=body, headers={'content-type': 'application/json', 'user-agent': 'Mozilla/5.0'})
bal = int(json.load(urllib.request.urlopen(req, timeout=30))['result'], 16)
print('balance now credits', bal // 10**15, 'tOKRW', bal / 1e18)
# inventory
print('\n## 4 stock')
held = {u: s for u, s in unit_shop.items() if s == 'choo-chu'}
gone = set(d.get('unit') for t, d in S)
exp_today = []
for e in L:
    if e['kind'] == 'expire' and e['data']['shop'] == 'choo-chu':
        gone |= set(e['data']['units'])
        if e['ts'] >= T0:
            exp_today.append(e)
live = [u for u in held if u not in gone]
print('expire events today', len(exp_today), 'units', sum(len(e['data']['units']) for e in exp_today), 'cost', sum(e['data']['cost'] for e in exp_today))
eb = collections.Counter()
ec = collections.Counter()
for e in exp_today:
    for s in e['data']['skus']:
        eb[cat.get(s, {}).get('name', s)[:24]] += 1
for e in exp_today:
    ec[D.datetime.fromtimestamp(e['ts'], KST).hour] += len(e['data']['units'])
print(' expired by sku', eb.most_common())
print(' expired by hour', sorted(ec.items()))
# known expiry from react observations
known = {}
for r in RX:
    o = str(r.get('observation', ''))
    for m in re.finditer(r'(u-[0-9a-f]{12})[^{}]{0,400}?expires_at\\?"?:\s*(\d{10})', o):
        known[m.group(1)] = int(m.group(2))
for t, d in S:
    if d.get('unit') and d.get('expires_at'): known[d['unit']] = d['expires_at']
bysku = collections.defaultdict(list)
for u in live:
    bysku[unit_sku[u]].append(u)
print('live units', len(live))
tot24 = 0; cost24 = 0; unk = 0
for s, us in sorted(bysku.items(), key=lambda x: -len(x[1])):
    c = cat.get(s, {})
    sh = c.get('shelf_hours')
    k24 = 0; kc = 0; est = 0; dead = 0
    for u in us:
        if u in known:
            e = known[u]
        elif sh:
            e = None
            lo = unit_sup[u] + sh * 3600 * 0.15; hi = unit_sup[u] + sh * 3600 * 1.0
            if hi <= NOW:
                dead += 1; continue
            if hi <= NOW + 86400:
                e = hi
            elif lo > NOW + 86400:
                e = lo
            else:
                est += 1; continue
        else:
            e = None
        if e and e <= NOW:
            dead += 1
        elif e and e <= NOW + 86400:
            k24 += 1; kc += sup_cost[u]
    tot24 += k24; cost24 += kc; unk += est
    sup = [hm(unit_sup[u]) for u in us]
    print(f'  {s} {c.get("name","?")[:26]} | {c.get("kind")} shelf {sh} | live {len(us)} | <24h {k24} cost {int(kc)} | uncertain {est} | past-expiry {dead} | cost/unit {int(sum(sup_cost[u] for u in us)/len(us))} | supplied {min(sup)}~{max(sup)}')
print('24h total', tot24, 'cost', int(cost24), 'uncertain', unk, 'known-expiry units', sum(1 for u in live if u in known))
print('\n## 5 competition since 16')
c16 = collections.Counter(shop_of(d) for t, d in S if t >= T16)
a16 = collections.Counter()
for t, d in S:
    if t >= T16: a16[shop_of(d)] += d.get('amount', 0)
rank = sorted(c16.items(), key=lambda x: -x[1])
for i, (s, n) in enumerate(rank[:8], 1):
    print(' ', i, s, n, a16[s])
print(' total', sum(c16.values()), 'shops', len(c16), 'our rank', [i for i, (s, n) in enumerate(rank, 1) if s == 'choo-chu'])
c0 = collections.Counter(shop_of(d) for t, d in S if t >= T0)
print(' today', c0.most_common(6), 'ours', c0.get('choo-chu'))
print('\n## 4b expected expiry next 24h (grade mixture, conditional on alive)')
G = [(0.25, .8, 1.0), (0.5, .45, .8), (0.25, .15, .45)]
def cdf(x):
    return sum(w * min(1, max(0, (x - lo) / (hi - lo))) for w, lo, hi in G)
EN = 0; EC = 0; rows = []
for s, us in bysku.items():
    sh = cat.get(s, {}).get('shelf_hours')
    if not sh: continue
    n = 0; c = 0; kn = 0
    for u in us:
        if u in known:
            kn += 1
            p = 1.0 if known[u] <= NOW + 86400 else 0.0
        else:
            a = (NOW - unit_sup[u]) / (sh * 3600); b = (NOW + 86400 - unit_sup[u]) / (sh * 3600)
            alive = 1 - cdf(a)
            p = 0 if alive <= 0 else (cdf(b) - cdf(a)) / alive
        n += p; c += p * sup_cost[u]
    EN += n; EC += c
    if n >= 0.5: rows.append((s, cat[s]['name'][:22], len(us), kn, round(n, 1), int(c)))
for r in sorted(rows, key=lambda r: -r[4]): print(' ', r)
print(' expected units', round(EN), 'expected cost', int(EC))
