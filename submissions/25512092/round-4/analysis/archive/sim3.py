import json, re, sys, datetime as D, urllib.request
from collections import Counter
R = sys.argv[1]
SW = '기한 국내산 신선 등급 가격 재고 상품 결제서 영수증 receipt 있나 있어 주세요 알려 얼마 오늘 구매 판매 시간 보관 다른 포장 구성 대한'.split()
NO, CD = '않겠|않을|안 ?살|아니|필요 ?없|취소|환불|보류', '전에|없는|않은|안 된|안 되면|않으면|없으면|면 |엉뚱|다른'
cat = json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))
V = set(re.findall('[가-힣]{2,}', ' '.join(c['name'] for c in cat if c['kind'] == 'food')))
d = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
d = d if isinstance(d, list) else d.get('shops') or list(d.values())
stock = [s for s in d if isinstance(s, dict) and s.get('name') == 'choo-chu'][0]['stock']
cd = {c['sku']: c for c in cat}
names = {k: cd[k]['name'] for k in stock if k in cd}
ok = lambda w: w[1:] and w[0] > '9' and not any(x in w for x in SW)
Q = lambda w: {w, re.sub('(이나|으로|이랑|[은는이가을를와과나도만의로랑요])$', '', w)}
def hit(w, t):
    return ok(w) and any(x.endswith(q) for x in re.findall('[가-힣A-Za-z]+', t) for q in Q(w) if q[1:])
T = D.datetime(2026,11,25,18,25,tzinfo=D.timezone(D.timedelta(hours=9))).timestamp()
recs = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8')]
recs = [r for r in recs if (r.get('ts') or 0) >= T][:55]
C = Counter()
for r in recs:
    s = r.get('text', ''); rej = 0; ex, ws = [], []
    for c in re.split('[?,!]|[.] |[.]$', s):
        if re.search(NO, c):
            rej |= not re.search(CD, c); continue
        *e, w = re.split('[말빼]고', c); ex += ' '.join(e).split(); ws += w.split()
    if rej: res, best = 'STOP', []
    else:
        it = [w for w in ws if ok(w) and Q(w) & V or any(hit(w, t) for t in names.values())]
        mt = [w for w in it if any(hit(w, t) for t in names.values())]
        fo = re.search('임박[^ ]* ?[말빼]고|신선한 ?[거것]|넉넉', s)
        best, bs = [], 0
        for k, t in names.items():
            if any(hit(w, t) for w in ex): continue
            core = [x for x in re.sub('[[(][^])]*[])]', '', t.split('/')[0]).split() if ok(x)]
            sc = len({w for w in ws if hit(w, t)})
            if not sc or (len(mt) * 2 <= len(it) and not all(x in s for x in core)): continue
            if sc > bs: best, bs = [t[:18]], sc
            elif sc == bs: best.append(t[:18])
        res = 'M%d' % bs if bs else 'DEFER'
    C[res[0]] += 1
    print(res.ljust(5), str(best[:3]).ljust(50), '|', s.replace('\n', ' ')[:75])
print(C)
