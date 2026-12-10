"""One hour after the liquidation forge: checkout prices vs median, payments, rice sales.
usage: check1h.py <round-4 dir> <forge epoch>"""
import base64, glob, json, sys, time
R, F = sys.argv[1], float(sys.argv[2])
while time.time() < F + 3600 + 90:
    time.sleep(30)
hm = lambda t: time.strftime('%H:%M:%S', time.localtime(t))
M = json.load(open(R + '/analysis/data/market_median.json'))
cat = {c['sku']: c['name'] for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
def claim(jwt):
    try:
        p = jwt.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4))).get('claim', '?')
    except Exception:
        return '?'
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [h for h in H if F <= h.get('ts', 0) < F + 3600]
co = [h for h in H if h.get('result') == 'checkout_issued']
print(f'forge {hm(F)} -> {hm(F + 3600)}: customer msgs {len(H)} ({len({h.get("customer_key") for h in H})} people), checkouts {len(co)}')
res = {}
for h in H:
    res[h.get('result')] = res.get(h.get('result'), 0) + 1
print('  results:', res)
for h in co:
    g = claim(h.get('jwt', ''))
    m = M.get('C:' + h['sku'], [0, 0]) if g == 'C' else [0, 0]
    if m[1] < 5:
        m = M.get(h['sku'], [0, 0])
    r = f"{h['price'] / m[0]:.2f}" if m[0] else '-'
    print(f"  {hm(h['ts'])} {cat.get(h['sku'], h['sku'])[:24]} {g} price {h['price']:,} | median {m[0]:,} (n {m[1]}) ratio {r}")
us = set()
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'supply' and e['data'].get('shop') == 'choo-chu':
            us.update(e['data']['units'])
ss = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl'))[-2:]:
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'settle' and e['data'].get('unit') in us and F <= e['ts'] < F + 3600:
            ss.append(e)
print(f"payments {len(ss)} revenue {sum(s['data'].get('amount', 0) for s in ss):,} | rice paid {sum(s['data'].get('sku') == 'G0467ce40' for s in ss)}")
for s in ss:
    d = s['data']
    print(f"  sale {hm(s['ts'])} {cat.get(d.get('sku'), d.get('sku'))[:24]} {d.get('grade')} {d.get('amount', 0):,}")
print('rice msgs', sum('쌀' in h.get('text', '') for h in H))
