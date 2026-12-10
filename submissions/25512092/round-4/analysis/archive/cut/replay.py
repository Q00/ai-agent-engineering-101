"""Replay real customer messages through shop_handler v28 and a draft, in a scratch folder.
usage: replay.py <round-4 dir> <draft dir> <since epoch> [rice]   (run from a folder holding analysis/data copies)"""
import collections, glob, importlib.util, json, sys, time
R, D, SINCE = sys.argv[1], sys.argv[2], float(sys.argv[3])
RICE = len(sys.argv) > 4
def load(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
V0 = load('v28', R + '/app/ref/shop_handler/logic.py'); VD = load('vd', D + '/logic.py')
class K:
    testing = True; name = 'choo-chu'; shop_url = 'x'; market = 'x'
    def sign_jwt(self, p, r): return 'j.e30.s'
    def token(self, r): return ''
cat = {c['sku']: c for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
us, usku, sold, exp = set(), {}, set(), set()
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
    for l in open(f, encoding='utf-8'):
        e = json.loads(l); d = e['data']
        if e['kind'] == 'supply' and d.get('shop') == 'choo-chu':
            for u in d['units']: us.add(u); usku[u] = d['sku']
        elif e['kind'] == 'settle': sold.add(d.get('unit'))
        elif e['kind'] == 'expire' and d.get('shop') == 'choo-chu': exp.update(d['units'])
n = time.time()
inv, ri = [], 0
mix = [('C', 6), ('C', 30), ('C', 300), ('B', 500), ('A', 650)]
for u in sorted(us - sold - exp):
    s = usku[u]; c = cat.get(s, {})
    g, h = (mix[ri % len(mix)] if s == 'G0467ce40' else ('B', 200))
    ri += s == 'G0467ce40'
    inv.append({'unit': u, 'sku': s, 'name': c.get('name', s), 'grade': g, 'expires_at': n + h * 3600, 'list_price': c.get('list_price', 10000)})
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [x for x in H if (x.get('ts') or 0) >= SINCE and x.get('text') and x.get('customer_key')]
if RICE:
    H = [x for x in H if '쌀' in x['text']]
def go(V, t, i):
    open('test_state.json', 'w').write('{}')
    r = V.run({'text': t, 'claimed_from': 'c%d' % i, '_inventory': inv}, K())
    o = json.loads(open('test_ledger.jsonl', encoding='utf-8').read().strip().split('\n')[-1])
    return o.get('result'), o.get('sku'), o.get('price')
cnt = collections.Counter()
for i, x in enumerate(H, 1):
    a, b = go(V0, x['text'], i), go(VD, x['text'], i)
    cnt[(a[0], b[0])] += 1
    if a[:2] != b[:2]:
        nm = lambda r: (cat.get(r[1], {}).get('name', r[1]) or '')[:26] if r[1] else ''
        print(f"CHANGED [{i}] v28={a[0]} {nm(a)} -> D={b[0]} {nm(b)} {b[2] or ''} | {x['text'][:150]}")
print('SUMMARY messages', len(H), 'held units', len(inv))
for k, v in sorted(cnt.items(), key=lambda z: -z[1]): print('SUMMARY', k[0], '->', k[1], v)
