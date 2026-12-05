import json, sys, os, datetime as D, importlib.util, collections, time
R, tool, out = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location('L', tool); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
cat = {c['sku']: c for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
stock = json.load(open(os.path.join(os.path.dirname(out), 'stock_1503.json'), encoding='utf-8'))
F4 = ('G1f5bc355', 'G36ca7485', 'G42d033fd', 'G35745411')
PLAN = {s: [('C', 3), ('B', 20)] for s in F4}
PLAN.update({'G159be1f8': [('C', 6), ('B', 40), ('A', 120)], 'G02595b69': [('C', 10), ('B', 30)], 'Ga64e8223': [('C', 20)], 'G8b1459bb': [('C', 20)], 'G1e6600a6': [('C', 5)], 'G132d1e4e': [('B', 70)]})
NOW = time.time()
us = []
for k in stock:
    for i, (g, h) in enumerate(PLAN.get(k, [('B', 600)])):
        us.append(dict(unit='u%s%d' % (k, i), sku=k, name=cat[k]['name'], category=cat[k]['category'], grade=g, cost=int(cat[k]['list_price'] * .5), list_price=cat[k]['list_price'], expires_at=NOW + h * 3600))
class K: testing = True; name = 'choo-chu'; shop_url = 'x'; market = 'x'
K.sign_jwt = staticmethod(lambda p, e: 'jwt-' + p['item'])
KST = D.timezone(D.timedelta(hours=9))
TA = D.datetime(2026, 11, 25, 18, 25, tzinfo=KST).timestamp()
TB = D.datetime(2026, 11, 25, 23, 55, tzinfo=KST).timestamp()
recs = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
A = [r for r in recs if (r.get('ts') or 0) >= TA][:55]
B = [r for r in recs if (r.get('ts') or 0) >= TB]
rows = []
for i, r in enumerate(A + B):
    for f in ('test_state.json', 'test_ledger.jsonl'):
        if os.path.exists(f): os.remove(f)
    o = L.run({'text': r['text'], 'claimed_from': 'c%d' % i, '_inventory': us}, K())
    why = json.loads(open('test_ledger.jsonl', encoding='utf-8').read().splitlines()[-1])['result']
    u = None
    if not o.get('defer'):
        sku = o['data']['checkout_jwt'][4:]
        g = o['reply'].split('등급(')[0][-1]
        u = [x for x in us if x['sku'] == sku and x['grade'] == g][0]
    rows.append(dict(i=i, set='55' if i < 55 else '15h', ck=(r.get('customer_key') or r.get('customer') or '')[:6], live=r.get('result'), live_sku=r.get('sku'), res=why,
                     sku=u and u['sku'], name=u and u['name'][:18], grade=u and u['grade'], h=u and round((u['expires_at'] - NOW) / 3600), text=r['text'].replace('\n', ' '), reply=o.get('reply')))
json.dump(rows, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
print(collections.Counter((x['set'], x['res']) for x in rows))
