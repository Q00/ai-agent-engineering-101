import json, re, sys, os, datetime as D, urllib.request, importlib.util, collections
R, tool, out = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location('L', tool); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
cat = {c['sku']: c for c in json.load(open('analysis/data/live_catalog.json', encoding='utf-8'))}
d = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
d = d if isinstance(d, list) else d.get('shops') or list(d.values())
stock = [s for s in d if isinstance(s, dict) and s.get('name') == 'choo-chu'][0]['stock']
us = [dict(unit='u' + k, sku=k, name=cat[k]['name'], category=cat[k]['category'], grade='B', cost=int(cat[k]['list_price'] * .5), list_price=cat[k]['list_price']) for k in stock]
class K: testing = True; name = 'choo-chu'; shop_url = 'x'; market = 'x'
K.sign_jwt = staticmethod(lambda p, e: 'jwt-' + p['item'])
T = D.datetime(2026,11,25,18,25,tzinfo=D.timezone(D.timedelta(hours=9))).timestamp()
recs = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8')]
recs = [r for r in recs if (r.get('ts') or 0) >= T][:55]
rows = []
for i, r in enumerate(recs):
    if os.path.exists('test_state.json'): os.remove('test_state.json')
    o = L.run({'text': r['text'], 'claimed_from': 'c%d' % i, '_inventory': us}, K())
    res = 'defer' if o.get('defer') else 'issue'
    why = json.loads(open('test_ledger.jsonl', encoding='utf-8').read().splitlines()[-1])['result']
    rows.append((r.get('customer_key', '')[:10], r.get('result'), r.get('name', '') or '', why, o.get('reply', '').split(' B등급')[0], r['text'].replace('\n', ' ').replace('|', '/')))
json.dump(rows, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
print(collections.Counter(x[3] for x in rows))
