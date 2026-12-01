"""Dry run of restock_list v2 for one supply window: virtual clock, fake market following agent-market server.py
(food grades A/B/C 25/50/25 %, cost bands x list price, surge from the observed market cost). Nothing is sent."""
import importlib.util, json, random, sys, collections, os
REPO, MEMO = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
HOLD = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {'G132d1e4e': 1}
cat = {c['sku']: c for c in json.load(open(REPO + '/analysis/data/live_catalog.json', encoding='utf-8'))}
import re
items = json.loads(re.search(r'목록\(순서대로\): (\[.*\])', open(MEMO, encoding='utf-8').read()).group(1))
GR = [('A', .25, (.55, .75)), ('B', .5, (.40, .60)), ('C', .25, (.25, .45))]
START_AFTER_OPEN, LAT, PAYLAT = 30, 1.0, 3.0


class Clock:
    t = 0.0
    def time(self): return self.t
    def sleep(self, s): self.t += s


def load():
    spec = importlib.util.spec_from_file_location('R', REPO + '/app/ref/restock_list/logic.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def trial(seed, verbose=False):
    random.seed(seed)
    m = load(); clk = Clock(); clk.t = 1e9
    opens = clk.t - START_AFTER_OPEN
    quotes = {}
    calls = []

    class R:
        def __init__(s, code, body): s.status_code, s.body, s.text = code, body, json.dumps(body)
        def json(s): return s.body

    class H:
        @staticmethod
        def get(url, **kw):
            clk.t += LAT
            if url.endswith('/api/restock'): return R(200, {'open': True, 'opens_at': opens, 'closes_at': opens + 180})
            return R(200, {'units': [{'unit': 'u%s%d' % (k, j), 'sku': k, 'expires_at': clk.t + 50 * 3600} for k, n in HOLD.items() for j in range(n)]})
        @staticmethod
        def post(url, json=None, **kw):
            clk.t += LAT
            calls.append(clk.t - t0)
            if 'quote' in json:
                REQ[0] += 0
                return R(200, {'ok': True})
            info = cat[json['sku']]; est = {i['sku']: i['est_cost'] for i in items}[json['sku']]
            f = max(1.0, est / (info['list_price'] * .5))
            us = []
            for _ in range(json['qty']):
                g = random.choices(GR, weights=[x[1] for x in GR])[0]
                us.append({'grade': g[0], 'kind': 'food', 'cost': int(info['list_price'] * random.uniform(*g[2]) * f)})
            tot = sum(u['cost'] for u in us)
            q = 'q%d' % len(quotes); quotes[q] = us
            return R(402, {'quote': q, 'total': tot, 'goods': tot, 'pay': {'to': '0x0', 'wei': str(tot), 'data': '0x'}, 'units': us})

    m.time = clk; m.httpx = H

    class K:
        testing = False; market = 'https://x'
        def token(self, e): return 't'
        def pay(self, to, wei, data, e): clk.t += PAYLAT; return '0xtx'
    t0 = clk.t
    cwd = os.getcwd()
    r = m.run({'items': items, 'max_spend': 30000, '_reserved': {}}, K())
    return r, clk.t - t0, calls


if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)) + '/dry')
    agg = collections.Counter(); qty = collections.Counter(); spent = []; el = []; res = collections.defaultdict(collections.Counter)
    for s in range(N):
        r, e, calls = trial(s)
        spent.append(r['spent']); el.append(e)
        for x in r['results']:
            res[x['sku']][x['result']] += 1
            if x['result'] == 'bought': qty[x['sku']] += x['qty']
    spent.sort(); el.sort()
    print('trials', N, '| spent median', spent[N // 2], 'p10', spent[N // 10], 'p90', spent[9 * N // 10], '| left median', 30000 - spent[N // 2], '| elapsed median %.0fs max %.0fs' % (el[N // 2], el[-1]))
    for i in items:
        c = res[i['sku']]
        print(i['sku'], cat[i['sku']]['name'][:14], 'target', i['target'], 'held', HOLD.get(i['sku'], 0), '|', ', '.join(f'{k} {v * 100 // N}%' for k, v in c.most_common()), '| avg qty bought %.2f' % (qty[i['sku']] / N))
    for seed in (1, 2, 3):
        r, e, calls = trial(seed)
        print('\nexample seed', seed, 'spent', r['spent'], 'left', 30000 - r['spent'], 'elapsed %.0fs' % e, 'supply calls', len(calls))
        for x in r['results']:
            print('  ', x['sku'], cat[x['sku']]['name'][:12], x['result'], 'held', x['held'], 'qty', x['qty'], 'total', x.get('total', '-'))
