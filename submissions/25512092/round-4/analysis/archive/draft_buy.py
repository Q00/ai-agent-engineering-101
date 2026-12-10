"""Draft purchase list: no-match inquiries (48h) -> catalog SKUs with shelf >= 72h, with market sales and cost. Read-only."""
import json, glob, re, time, collections, statistics as st, sys
from math import ceil
R = sys.argv[1]
NOW = time.time(); T = NOW - 48 * 3600
cat = {x['sku']: x for x in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
L = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')): L += [json.loads(l) for l in open(f, encoding='utf-8')]
seen = set(); L = [e for e in L if not (e['seq'] in seen or seen.add(e['seq']))]
uc, us = {}, {}
cost48 = collections.defaultdict(list)
for e in L:
    if e['kind'] == 'supply':
        d = e['data']
        for u in d['units']: uc[u] = d['total'] / max(1, d['qty']); us[u] = d['shop']
        if e['ts'] >= T: cost48[d['sku']] += [d['total'] / max(1, d['qty'])] * d['qty']
sales = collections.defaultdict(list); gsales = collections.defaultdict(collections.Counter)
for e in L:
    if e['kind'] == 'settle' and e['ts'] >= T and 'amount' in e['data']:
        d = e['data']; sales[d['sku']].append(d['amount']); gsales[d['sku']][d['grade']] += 1
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [r for r in H if (r.get('ts') or 0) >= T and r['result'] in ('defer_nomatch', 'defer_cond')]
print('no-match/cond messages 48h', len(H), 'customers', len({r.get('customer_key') for r in H}))
# keyword -> count of distinct customers asking (only positive asks: drop "X은 필요 없/괜찮/말고")
KW = ['사과', '부추', '시금치', '감태', '몽베스트', '생수', '치아바타', '소금빵', '빵', '계란', '달걀', '두유', '김치', '깻잎', '감자', '양파', '청국장', '된장', '고구마',
      '방울토마토', '토마토', '버섯', '배추', '두부', '우유', '요거트', '돼지', '앞다리', '삼겹', '소고기', '한우', '닭', '생선', '고등어', '오징어', '새우', '해조', '미역', '김',
      '라면', '커피', '차', '견과', '바나나', '귤', '배', '딸기', '포도', '초밥', '떡', '파스타', '국수', '참치', '햄', '스팸', '치즈', '쌈채소', '상추', '나물', '오이', '당근', '애호박', '대파', '마늘', '셔틀콕', '세제', '휴지', '필름']
neg = lambda t, k: re.search(re.escape(k) + r'\S{0,3}\s?(은|는)?\s?(필요 ?없|괜찮|말고|아니|안 ?사|이미)', t)
ask = collections.defaultdict(set); skuask = collections.defaultdict(set)
for r in H:
    t = r.get('text') or ''; c = r.get('customer_key') or r.get('customer')
    for s in re.findall(r'G[0-9a-f]{8}', t):
        if s in cat: skuask[s].add(c)
    for k in KW:
        if k in t and not neg(t, k): ask[k].add(c)
print('\nkeywords by distinct customers:')
print(', '.join(f'{k} {len(v)}' for k, v in sorted(ask.items(), key=lambda kv: -len(kv[1]))[:40]))
print('\nexplicit SKU asks:', ', '.join(f"{s} {cat[s]['name'][:14]} {len(v)}" for s, v in sorted(skuask.items(), key=lambda kv: -len(kv[1]))[:15]))
# candidates per keyword: catalog SKUs whose name has the keyword, shelf >= 72h, ranked by market sales 48h
M = json.load(open(R + '/analysis/data/market_median.json'))
print('\n| kw | asks | sku | name | shelf h | list | mkt sales 48h (grades) | median | est_cost (48h supply median) |')
for k, v in sorted(ask.items(), key=lambda kv: -len(kv[1]))[:30]:
    cands = [s for s, x in cat.items() if k in x['name'] and (x.get('shelf_hours') or 0) >= 72]
    cands.sort(key=lambda s: -len(sales[s]))
    for s in cands[:2]:
        if not sales[s] and not cost48[s]: continue
        print(f"| {k} | {len(v)} | {s} | {cat[s]['name'][:22]} | {cat[s].get('shelf_hours')} | {cat[s]['list_price']} | {len(sales[s])} {dict(gsales[s])} | {M.get(s, [0, 0])[0]} ({M.get(s, [0, 0])[1]}) | {round(st.median(cost48[s])) if cost48[s] else '-'} (n {len(cost48[s])}) |")
for s, v in skuask.items():
    x = cat[s]
    print(f"| SKU | {len(v)} | {s} | {x['name'][:22]} | {x.get('shelf_hours')} | {x['list_price']} | {len(sales[s])} {dict(gsales[s])} | {M.get(s, [0, 0])[0]} ({M.get(s, [0, 0])[1]}) | {round(st.median(cost48[s])) if cost48[s] else '-'} (n {len(cost48[s])}) |")
