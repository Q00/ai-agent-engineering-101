import json, glob, collections, datetime as D, urllib.request, sys
R = sys.argv[1]
K = D.timezone(D.timedelta(hours=9))
T15 = D.datetime(2026, 11, 26, 15, 0, tzinfo=K).timestamp()
T0 = D.datetime(2026, 11, 26, 0, 0, tzinfo=K).timestamp()
cat = {x['sku']: x for x in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
M = json.load(open(R + '/analysis/data/market_median.json'))
L = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')): L += [json.loads(l) for l in open(f, encoding='utf-8')]
seen = set(); L = [e for e in L if not (e['seq'] in seen or seen.add(e['seq']))]
uc, us = {}, {}
for e in L:
    if e['kind'] == 'supply':
        for u in e['data']['units']: uc[u] = e['data']['total'] / max(1, e['data']['qty']); us[u] = e['data']['shop']
ours = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle' and us.get(e['data'].get('unit')) == 'choo-chu']
sup = [(e['ts'], e['data']) for e in L if e['kind'] == 'supply' and e['data']['shop'] == 'choo-chu']
exp = [(e['ts'], e['data']) for e in L if e['kind'] == 'expire' and e['data']['shop'] == 'choo-chu']
d = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
d = d if isinstance(d, list) else d.get('shops')
stock = [s for s in d if s.get('name') == 'choo-chu'][0]['stock']
print('ledger last', D.datetime.fromtimestamp(L[-1]['ts'], K).strftime('%m/%d %H:%M'))
for lab, t0 in (('since 15:00', T15), ('today', T0)):
    so = [(t, x) for t, x in ours if t >= t0]; su = [(t, x) for t, x in sup if t >= t0]; ex = [(t, x) for t, x in exp if t >= t0]
    rev = sum(x['amount'] for t, x in so); fee = sum(x.get('shop_fee', 0) for t, x in so); cogs = sum(uc.get(x['unit'], 0) for t, x in so)
    buy = sum(x['total'] for t, x in su); exc = sum(x['cost'] for t, x in ex)
    print(f'{lab}: sales {len(so)} revenue {rev:,} fee {fee:,} net {rev-fee:,} cogs {round(cogs):,} gross profit {round(rev-fee-cogs):,} | bought {sum(x["qty"] for t,x in su)} units {buy:,} | expired {sum(len(x["units"]) for t,x in ex)} units cost {exc:,}')
    if lab == 'since 15:00':
        bq = collections.Counter(); sq = collections.Counter(); sa = collections.defaultdict(list)
        for t, x in su: bq[x['sku']] += x['qty']
        for t, x in so: sq[x['sku']] += 1; sa[x['sku']].append(x['amount'])
        for s in sorted(set(bq) | set(sq), key=lambda s: (-sq[s], -bq[s])):
            m = M.get(s, [0, 0])
            avg = round(sum(sa[s]) / len(sa[s])) if sa[s] else None
            print(f"| {cat[s]['name'][:16]} | {bq[s]} | {sq[s]} | {format(avg, ',') if avg else '—'} | {m[0]:,} ({m[1]}) | {stock.get(s, 0)} |")
        for t, x in so: print('  sale', D.datetime.fromtimestamp(t, K).strftime('%H:%M'), cat[x['sku']]['name'][:14], x['grade'], x['amount'], 'cost', round(uc.get(x['unit'], 0)))
print('stock units now', sum(stock.values()))
