"""Summary since the new rule (11/26 18:26:42) for the owner's return. Read-only."""
import json, glob, collections, datetime as D, time, sys, statistics as st, urllib.request
R = sys.argv[1]
K = D.timezone(D.timedelta(hours=9))
fm = lambda t: D.datetime.fromtimestamp(t, K).strftime('%m/%d %H:%M')
RULE = D.datetime(2026, 11, 26, 18, 26, 42, tzinfo=K).timestamp()
T15 = D.datetime(2026, 11, 26, 15, 0, tzinfo=K).timestamp()
NOW = time.time()
cat = {x['sku']: x for x in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
M = json.load(open(R + '/analysis/data/market_median.json'))
med = lambda s: M.get(s, [0, 0])
L = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')): L += [json.loads(l) for l in open(f, encoding='utf-8')]
seen = set(); L = [e for e in L if not (e['seq'] in seen or seen.add(e['seq']))]
uc, us, ut, usku = {}, {}, {}, {}
for e in L:
    if e['kind'] == 'supply':
        d = e['data']
        for u in d['units']: uc[u] = d['total'] / max(1, d['qty']); us[u] = d['shop']; ut[u] = e['ts']; usku[u] = d['sku']
ours = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle' and us.get(e['data'].get('unit')) == 'choo-chu']
exps = [(e['ts'], e['data']) for e in L if e['kind'] == 'expire' and e['data']['shop'] == 'choo-chu']
sup = [(e['ts'], e['data']) for e in L if e['kind'] == 'supply' and e['data']['shop'] == 'choo-chu']
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [r for r in H if (r.get('ts') or 0) >= RULE]
print('ledger last', fm(L[-1]['ts']), '| now', fm(NOW))
# 6h buckets
print('\n| 구간 | 손님 메시지 | 결제서 (임박/정상) | 결제 | 매출 | 결제서 가격/중앙값 | 판매가/중앙값 | 만료 (원가) |\n|---|---|---|---|---|---|---|---|')
t = RULE; tot = collections.Counter()
while t < NOW:
    e = min(t + 6 * 3600, NOW)
    h = [r for r in H if t <= r['ts'] < e]
    iss = [r for r in h if r['result'] == 'checkout_issued']
    imm = [r for r in iss if med(r.get('sku'))[0] and r.get('price') and r['price'] < .5 * med(r['sku'])[0]]
    w = [(a, d) for a, d in ours if t <= a < e]
    rr = [r['price'] / med(r['sku'])[0] for r in iss if r.get('price') and med(r.get('sku'))[1] > 4]
    sr = [d['amount'] / med(d['sku'])[0] for a, d in w if med(d['sku'])[1] > 4]
    ex = [(a, d) for a, d in exps if t <= a < e]
    nx = sum(len(d['units']) for a, d in ex); cx = sum(d['cost'] for a, d in ex)
    print(f"| {fm(t)}~{fm(e)[6:]} | {len(h)} | {len(iss)} ({len(imm)}/{len(iss) - len(imm)}) | {len(w)} | {sum(d['amount'] for a, d in w):,} | {st.median(rr):.2f} | {st.median(sr):.2f} | {nx} ({cx:,}) |".replace('| nan', '| —') if rr and sr else
          f"| {fm(t)}~{fm(e)[6:]} | {len(h)} | {len(iss)} ({len(imm)}/{len(iss) - len(imm)}) | {len(w)} | {sum(d['amount'] for a, d in w):,} | {f'{st.median(rr):.2f}' if rr else '—'} | {f'{st.median(sr):.2f}' if sr else '—'} | {nx} ({cx:,}) |")
    tot.update(msg=len(h), iss=len(iss), imm=len(imm), sold=len(w), rev=sum(d['amount'] for a, d in w), nx=nx, cx=cx)
    t = e
iss = [r for r in H if r['result'] == 'checkout_issued']
rr = [r['price'] / med(r['sku'])[0] for r in iss if r.get('price') and med(r.get('sku'))[1] > 4]
w = [(a, d) for a, d in ours if a >= RULE]
sr = [d['amount'] / med(d['sku'])[0] for a, d in w if med(d['sku'])[1] > 4]
print(f"| **합계** | {tot['msg']} | {tot['iss']} ({tot['imm']}/{tot['iss'] - tot['imm']}) | {tot['sold']} | {tot['rev']:,} | {st.median(rr):.2f} | {st.median(sr):.2f} | {tot['nx']} ({tot['cx']:,}) |")
print('results', dict(collections.Counter(r['result'] for r in H)))
conv = {d['unit'] for a, d in w}
print('checkout -> paid', sum(1 for r in iss if r.get('unit') in conv), '/', len(iss))
fee = sum(d.get('shop_fee', 0) for a, d in w); cogs = sum(uc.get(d['unit'], 0) for a, d in w)
print('sales', len(w), 'rev', tot['rev'], 'fee', fee, 'cogs', round(cogs), 'profit', round(tot['rev'] - fee - cogs))
# stock now
try:
    dd = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
    dd = dd if isinstance(dd, list) else dd.get('shops'); me = [s for s in dd if s.get('name') == 'choo-chu'][0]; stock = me['stock']
    print('shop keys', [k for k in me if k != 'stock'], {k: me[k] for k in me if k in ('wallet', 'balance', 'rating', 'reputation', 'sales')})
except Exception as ex:
    stock = {}; print('shops err', ex)
# held units -> supply time, estimate remaining hours
sold_u = {d['unit'] for a, d in ours}; exp_u = {u for a, d in exps for u in d['units']}
held = collections.defaultdict(list)
for u, s in us.items():
    if s == 'choo-chu' and u not in sold_u and u not in exp_u: held[usku[u]].append(ut[u])
print('\n## sales table (since 11/26 15:00 bought, since rule sold)')
bq = collections.Counter(); sq = collections.Counter(); sa = collections.defaultdict(list); eq = collections.Counter(); ec = collections.Counter()
for a, d in sup:
    if a >= T15: bq[d['sku']] += d['qty']
for a, d in ours:
    if a >= RULE: sq[d['sku']] += 1; sa[d['sku']].append(d['amount'])
for a, d in exps:
    if a >= RULE:
        for u in d['units']: eq[usku.get(u, d['skus'][0])] += 1; ec[usku.get(u, d['skus'][0])] += uc.get(u, 0)
print('| 품목 | 산(11/26 15시~) | 팔림(18:26~) | 평균 판매가 | 중앙값(건수) | 만료(18:26~) | 만료 원가 | 남음 |\n|---|---|---|---|---|---|---|---|')
for s in sorted(set(bq) | set(sq) | set(eq) | set(stock), key=lambda s: (-sq[s], -ec[s])):
    m = med(s); avg = round(sum(sa[s]) / len(sa[s])) if sa[s] else None
    print(f"| {cat[s]['name'][:18]} | {bq[s]} | {sq[s]} | {format(avg, ',') if avg else '—'} | {m[0]:,} ({m[1]}) | {eq[s]} | {round(ec[s]):,} | {stock.get(s, 0)} |")
print('stock total', sum(stock.values()), '| held by ledger', sum(len(v) for v in held.values()))
print('\n## held units, est. remaining hours (grade band unknown: A up to 1.0, C as low as .15 of shelf)')
rows = []
for s, ts in held.items():
    sh = cat[s].get('shelf_hours') or 0
    for t0 in ts:
        el = (NOW - t0) / 3600
        rows.append((s, sh, el, sh * 1.0 - el, max(0, sh * .15 - el)))
g = collections.defaultdict(list)
for r in rows: g[r[0]].append(r)
for s, rs in sorted(g.items(), key=lambda kv: min(x[3] for x in kv[1])):
    mx = max(x[3] for x in rs)
    print(f"{s} {cat[s]['name'][:22]} n={len(rs)} shelf {rs[0][1]}h elapsed {min(x[2] for x in rs):.0f}-{max(x[2] for x in rs):.0f}h  max left {mx:.0f}h {'<24h SURE' if mx <= 24 else ''}")
