import json, re, sys, datetime as D, urllib.request
R = sys.argv[1]
SW = '기한 국내산 신선 등급 가격 재고 상품 결제서 영수증 receipt 있나 있어 주세요 알려 얼마'.split()
NO = '않겠|안 ?살|아니|필요 ?없|취소|환불|보류'
CD = sys.argv[2] if len(sys.argv) > 2 else '전에는|전엔|없는|않은|안 된|안 되면|않으면|없으면|면 |엉뚱|다른'
cat = json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))
VOC = set(re.findall('[가-힣]{2,}', ' '.join(c['name'] for c in cat if c['kind'] == 'food')))
d = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
d = d if isinstance(d, list) else d.get('shops') or list(d.values())
stock = [s for s in d if isinstance(s, dict) and s.get('name') == 'choo-chu'][0]['stock']
cd = {c['sku']: c for c in cat}
names = {k: cd[k]['name'] for k in stock if k in cd}
ok = lambda w: w[1:] and w[0] > '9' and not any(x in w for x in SW)
hit = lambda w, t: ok(w) and w[:2] in t
stem = lambda w: re.sub('(이나|으로|이랑|[은는이가을를와과나도만의로랑])$', '', w.strip('()[]·'))
T = D.datetime(2026,11,25,18,25,tzinfo=D.timezone(D.timedelta(hours=9))).timestamp()
rows = []
for l in open(R + '/ledger.jsonl', encoding='utf-8'):
    r = json.loads(l)
    if (r.get('ts') or 0) < T: continue
    s = r.get('text', ''); rej = 0; ex, ws = [], []
    for c in re.split('[?,!]|[.] |[.]$', s):
        if re.search(NO, c):
            if not re.search(CD, c): rej = 1; ex += c.split()
            continue
        *e, w = re.split('[말빼]고', c); ex += ' '.join(e).split(); ws += w.split()
    items = {stem(w) for w in ws if ok(w) and len(stem(w)) > 1 and stem(w) in VOC} | {w[:2] for w in ws if any(hit(w, t) for t in names.values())}
    best, bs = [], 0
    for k, t in names.items():
        if any(hit(w, t) for w in ex): continue
        m = {w[:2] for w in ws if hit(w, t)}
        full = all(x in s for x in t.split() if ok(x))
        sc = len(m) if (len(m) * 2 > len({stem(w) for w in ws if ok(w) and stem(w) in VOC and w[:2] not in m} | m) or full) else 0
        if sc > bs: best, bs = [t[:16]], sc
        elif sc == bs and sc: best.append(t[:16])
    res = 'STOP' if rej and not bs else ('M%d' % bs if bs else 'DEFER')
    rows.append((r.get('customer_key', '')[:8], res, best[:3], s.replace('\n', ' ')[:70], [stem(w) for w in ws if ok(w) and stem(w) in VOC][:8]))
for x in rows: print(x[1].ljust(5), str(x[2]).ljust(46), '|', x[3], '| items', x[4])
from collections import Counter; print(Counter(x[1][0] for x in rows))
