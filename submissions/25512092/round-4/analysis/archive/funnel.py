import json, glob, re, collections, datetime as D, time, sys, statistics as st
R = sys.argv[1]
K = D.timezone(D.timedelta(hours=9))
NOW = time.time(); T = NOW - 86400
hm = lambda t: D.datetime.fromtimestamp(t, K).strftime('%m/%d %H:%M')
cat = {x['sku']: x for x in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
M = json.load(open(R + '/analysis/data/market_median.json'))
L = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')): L += [json.loads(l) for l in open(f, encoding='utf-8')]
seen = set(); L = [e for e in L if not (e['seq'] in seen or seen.add(e['seq']))]
us = {}; uc = {}; url2 = {}
for e in L:
    d = e['data']
    if e['kind'] == 'supply':
        for u in d['units']: us[u] = d['shop']; uc[u] = d['total'] / max(1, d['qty'])
    if e['kind'] == 'join' and d.get('role') == 'shop' and d.get('url'): url2[d['url']] = d['name']
shop_of = lambda d: us.get(d.get('unit')) or url2.get(d.get('shop')) or d.get('shop')
S = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle' and 'amount' in e['data']]
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [dict(r, customer_key=r.get('customer_key') or r.get('customer') or '?', text=r.get('text') or '') for r in H if (r.get('ts') or 0) >= T]
RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
RX = [r for r in RX if (r.get('ts') or 0) >= T - 3600]
print('window', hm(T), '~', hm(NOW), '| ledger last', hm(L[-1]['ts']))
# runs: from first action after a sleep to the sleep action
runs = []; start = None
for r in RX:
    if start is None: start = r['ts']
    if r.get('action') == 'sleep':
        runs.append((start, r['ts'], [x.get('action') for x in RX if start <= x['ts'] <= r['ts']])); start = None
def busy_at(t):
    for a, b, acts in runs:
        if a - 5 <= t <= b: return 'forge' if any(x in ('forge_tool', 'app_ref_code') for x in acts) else 'run'
    return 'asleep'
# funnel
res = collections.Counter(r['result'] for r in H)
cust = {r['customer_key'] for r in H}
issued = [r for r in H if r['result'] == 'checkout_issued']
defers = [r for r in H if r['result'].startswith('defer')]
ours = [(t, d) for t, d in S if t >= T and shop_of(d) == 'choo-chu']
quotes = [r for r in RX if r.get('action') == 'quote' and r['ts'] >= T]
replies = [r for r in RX if r.get('action') == 'reply' and r['ts'] >= T]
# match defers to LLM reply
lat = []; busy = collections.Counter(); unanswered = []
qi = 0
for r in defers:
    c, t = r['customer_key'], r['ts']
    q = next((x for x in quotes if x['args'].get('customer_key') == c and t - 2 <= x['ts'] <= t + 600), None)
    rep = None
    if q:
        rep = next((x for x in replies if q['ts'] <= x['ts'] <= q['ts'] + 120), None)
    st_ = busy_at(t)
    if rep and str(rep.get('observation', '')).startswith('sent') and rep['ts'] - t <= 85:
        lat.append(rep['ts'] - t); busy[(st_, 'answered')] += 1
    else:
        unanswered.append((r, st_, (rep['ts'] - t) if rep else None)); busy[(st_, 'busy-reply')] += 1
def qk(x):
    try:
        return json.loads(x['observation'])['result']['ok']
    except Exception:
        return None
qok = sum(1 for x in quotes if qk(x) is True)
print('\n## funnel (24h)')
print('messages', len(H), 'customers', len(cust), '| results', dict(res))
print('answered: handler checkout', res['checkout_issued'] + res['checkout_reused'], '| LLM reply within 80s', len(lat), '| busy reply (no answer in 80s)', len(unanswered))
print('price shown: checkouts', len(issued), '+ LLM quote ok', qok, '| LLM quote calls', len(quotes))
print('paid', len(ours), 'buyers', len({d['buyer'] for t, d in ours}))
if lat: print('LLM reply latency s: median', round(st.median(lat)), 'p90', round(sorted(lat)[int(len(lat) * .9) - 1]), 'n', len(lat))
print('state at defer arrival', dict(busy))
print('unanswered latencies', sorted([round(x) for _, _, x in unanswered if x is not None])[:30], 'none', sum(1 for _, _, x in unanswered if x is None))
# agent time split
tot = NOW - T; inrun = sum(min(b, NOW) - max(a, T) for a, b, acts in runs if b > T)
forge = sum(min(b, NOW) - max(a, T) for a, b, acts in runs if b > T and any(x in ('forge_tool', 'app_ref_code') for x in acts))
print('agent time in runs %.0f%% (forge runs %.0f%%), asleep %.0f%%' % (100 * inrun / tot, 100 * forge / tot, 100 - 100 * inrun / tot))
# non-buyers
paid_buyers = {d['buyer'] for t, d in ours}
last = {}
for r in H: last[r['customer_key']] = r
CL = [('signature', '서명|검증'), ('grade/expiry', 'C ?등급|임박|기한|넉넉|신선|등급'), ('price', '비싸|가격이|깎|할인|예산|안팎|원 이하'), ('size', '소량|소포장|많아서|1kg은|한 끼|분량'), ('no stock', None)]
cls = collections.Counter(); ex = []
offer = {}
for r in issued: offer.setdefault(r['customer_key'], []).append((r['ts'], r.get('sku'), r.get('price')))
elsewhere = []
for c, r in last.items():
    if c in paid_buyers: continue
    t = r['text']
    k = 'other'
    if r['result'] == 'defer_nomatch': k = 'no stock / no match'
    for name, pat in CL:
        if pat and re.search(pat, t): k = name; break
    if any(u[0]['customer_key'] == c for u in unanswered) and k == 'other': k = 'busy reply'
    cls[k] += 1
    # bought elsewhere after first contact
    t0 = min(x['ts'] for x in H if x['customer_key'] == c)
    buys = [(tt, d) for tt, d in S if d['buyer'] == c and tt >= t0 and shop_of(d) != 'choo-chu']
    for tt, d in buys:
        o = [x for x in offer.get(c, []) if x[1] == d['sku']]
        elsewhere.append((c, d['sku'], cat.get(d['sku'], {}).get('name', '?')[:16], shop_of(d), d['amount'], d['grade'], o[-1][2] if o else None, M.get(d['sku'], [0, 0])[0]))
print('\n## non-buyers', sum(cls.values()), dict(cls))
print('non-buyers who bought elsewhere', len({x[0] for x in elsewhere}), 'purchases', len(elsewhere))
same = [x for x in elsewhere if x[6]]
print('same SKU we offered:', len(same))
for x in same: print('  ', x)
print('other purchases (sample):')
for x in elsewhere[:25]: print('  ', x[1], x[2], 'at', str(x[3])[:22], x[4], x[5], '| our offer', x[6], '| median', x[7])
# what did we offer vs market median
diffs = [(r.get('price'), M.get(r.get('sku'), [0, 0])[0]) for r in issued if r.get('price')]
print('\nour checkout price / median (issued):', round(st.median([p / m for p, m in diffs if m]), 2) if diffs else None, 'n', len(diffs))
# top shops
print('\n## top shops (24h)')
c24 = collections.Counter(shop_of(d) for t, d in S if t >= T)
for s, n in c24.most_common(5):
    rat = [d['amount'] / M[d['sku']][0] for t, d in S if t >= T and shop_of(d) == s and M.get(d.get('sku'), [0, 0])[1] > 4]
    gr = collections.Counter(d['grade'] for t, d in S if t >= T and shop_of(d) == s)
    skus = len({d['sku'] for t, d in S if t >= T and shop_of(d) == s})
    print(' ', s, n, 'price/median', round(st.median(rat), 2) if rat else None, 'grades', dict(gr), 'skus', skus)
print('  choo-chu', c24.get('choo-chu', 0))

print('\n## non-buyers by last interaction')
cls2 = collections.Counter(); sub = collections.Counter()
for c, r in last.items():
    if c in paid_buyers: continue
    res_ = r['result']
    if res_.startswith('checkout'):
        p = r.get('price'); m = M.get(r.get('sku'), [0, 0])[0]
        o = [x for x in issued if x['customer_key'] == c]
        p = o[-1].get('price') if o else p; sk = o[-1].get('sku') if o else r.get('sku'); m = M.get(sk, [0, 0])[0]
        k = 'checkout, near-expiry price (<50% median)' if m and p and p < .5 * m else 'checkout, normal price'
    elif res_ == 'defer_nomatch':
        k = 'no match / not in stock'
    elif res_ == 'defer_stop':
        k = 'refused (C/expiry words)' if re.search('C ?등급|임박|기한|시간|넉넉|신선|짧', r['text']) else 'refused (other)'
    else:
        k = res_
    if any(u[0]['customer_key'] == c and u[0]['ts'] == r['ts'] for u in unanswered): k += ' + busy reply'
    cls2[k] += 1
print(dict(cls2))
imm = [r for r in issued if r.get('price') and M.get(r.get('sku'), [0, 0])[0] and r['price'] < .5 * M[r['sku']][0]]
print('issued checkouts at <50% of median (near-expiry):', len(imm), '/', len(issued))
cond = {r['customer_key'] for r in H if re.search('C ?등급.{0,12}(제외|말고|않|안 ?사)|임박.{0,6}(제외|말고|않|안 ?사)|넉넉|충분|기한이 (짧|너무)|신선한 (상품|것|거)', r['text'])}
print('customers who explicitly reject C / near-expiry at least once:', len(cond), '/', len(cust))
gb = collections.Counter(d['grade'] for c in cust if c not in paid_buyers for tt, d in S if d['buyer'] == c and tt >= T and shop_of(d) != 'choo-chu')
print('grades non-buyers bought elsewhere:', dict(gb))
pr = [d['amount'] / M[d['sku']][0] for c in cust if c not in paid_buyers for tt, d in S if d['buyer'] == c and tt >= T and shop_of(d) != 'choo-chu' and M.get(d['sku'], [0, 0])[1] > 4]
print('price/median they paid elsewhere: median', round(st.median(pr), 2) if pr else None, 'n', len(pr))
our = [d['amount'] / M[d['sku']][0] for t, d in ours if M.get(d['sku'], [0, 0])[1] > 4]
print('our sales price/median: median', round(st.median(our), 2) if our else None, 'grades', dict(collections.Counter(d['grade'] for t, d in ours)))
