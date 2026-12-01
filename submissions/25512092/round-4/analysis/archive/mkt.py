import json, collections, statistics, re, math, glob, urllib.request

OUT = r'C:/Users/108/AppData/Local/Temp/claude/957522f89e1a9e7d/f88bb339-1ccc-4774-8c65-ec889af03b03/scratchpad/mkt_out.json'
req = urllib.request.Request('https://market.ourolabs.ai/api/catalog', headers={'user-agent': 'Mozilla/5.0'})
cat = {x['sku']: x for x in json.load(urllib.request.urlopen(req, timeout=60))}
L = [json.loads(l) for l in open(glob.glob('analysis/data/ledger-*.jsonl')[0], encoding='utf-8')]
r4 = [e for e in L if e['round'] == 4]
url2name = {}
for e in r4:
    if e['kind'] == 'join':
        url2name[(e['data'].get('url') or '').rstrip('/')] = e['data'].get('name')


def shopname(u):
    u = (u or '').rstrip('/')
    if u in url2name:
        return url2name[u]
    return u.split('/shop/')[-1] if '/shop/' in u else u[:40]


st = [e['data'] for e in r4 if e['kind'] == 'settle']
sup = [e['data'] for e in r4 if e['kind'] == 'supply']
out = {'n_settles': len(st)}

by_sku = collections.defaultdict(list)
for s in st:
    by_sku[s['sku']].append(s)
rows = []
for sku, xs in by_sku.items():
    c = cat.get(sku, {})
    lp = c.get('list_price')
    amts = [x['amount'] for x in xs]
    rows.append(dict(sku=sku, name=(xs[0].get('name') or c.get('name', ''))[:34], cat=c.get('category', '?').split('>')[-1],
                     kind=c.get('kind'), n=len(xs), avg=round(statistics.mean(amts)), lp=lp,
                     pct=round(100 * statistics.mean(amts) / lp) if lp else None,
                     grades=dict(collections.Counter(x.get('grade') for x in xs)), shelf=c.get('shelf_hours')))
rows.sort(key=lambda r: -r['n'])
out['top_sku'] = rows[:15]

bycat = collections.defaultdict(list)
for s in st:
    c = cat.get(s['sku'], {})
    if c.get('list_price'):
        bycat[c.get('category', '?')].append(s['amount'] / c['list_price'])
out['top_cat'] = sorted([(k.split('>')[-1], k.split('>')[0], len(v), round(100 * statistics.median(v)),
                          round(100 * min(v)), round(100 * max(v))) for k, v in bycat.items()], key=lambda x: -x[2])[:15]

shops = collections.Counter(shopname(s['shop']) for s in st)
out['shops'] = shops.most_common(10)
out['n_shops_selling'] = len(shops)
out['our_settles'] = shops.get('choo-chu', 0)

ratios = []
kind_r = collections.defaultdict(list)
for s in st:
    c = cat.get(s['sku'], {})
    if c.get('list_price'):
        r = s['amount'] / c['list_price']
        ratios.append(r)
        kind_r[c.get('kind')].append(r)
bins = collections.Counter(min(12, int(r * 10)) for r in ratios)
out['ratio_bins'] = {(f'{b * 10}-{b * 10 + 9}%' if b < 12 else '120%+'): n for b, n in sorted(bins.items())}
out['ratio_q'] = [round(100 * q) for q in statistics.quantiles(ratios, n=4)]
out['ratio_kind'] = {k: (len(v), round(100 * statistics.median(v))) for k, v in kind_r.items()}

cr = []
for d in sup:
    c = cat.get(d['sku'], {})
    if c.get('list_price') and d.get('qty'):
        cr.append((d['total'] / d['qty']) / c['list_price'])
out['cost_ratio_q'] = [round(100 * q) for q in statistics.quantiles(cr, n=4)]
med = statistics.median(cr)
out['floor_pct'] = {lp: round(100 * math.ceil((lp * med * 1.1 + 210) / 0.99) / lp) for lp in (3000, 10000, 15000, 30000)}

msgs = []
for l in open('ledger.jsonl', encoding='utf-8'):
    d = json.loads(l)
    who = str(d.get('customer') or d.get('customer_key') or '')
    if d.get('message') and d.get('result') != 'checkout_issued' and not who.startswith(('test', 'ctx-', 'other-')):
        msgs.append(d['message'])
inq = [json.loads(l) for l in open('analysis/data/inquiries.jsonl', encoding='utf-8')]
for d in inq:
    if d['kind'] in ('ledger_log', 'shop_handler') and d.get('message') and not str(d.get('customer') or '').startswith('test'):
        msgs.append(d['message'])
replies = [d.get('our_reply', '') for d in inq if d['kind'] == 'reply']
nostock = [t for t in replies if re.search(r'재고가 없|재고 없|없습니다|재고가 0|재고 0|품절', t)]
WORDS = ['쌀', '계란', '두부', '김치', '나물', '시금치', '콩나물', '채소', '과일', '사과', '귤', '우유', '요거트', '치즈',
         '빵', '떡볶이', '떡', '라면', '국수', '커피', '보리차', '녹차', '생수', '돼지고기', '소고기', '닭', '고기', '생선',
         '가자미', '고등어', '새우', '젓갈', '멸치', '미역', '과자', '반찬', '햇반', '즉석', '카레', '참기름', '식용유', '간장',
         '된장', '고추장', '설탕', '소금', '세제', '휴지', '치약', '칫솔', '샴푸', '물티슈', '청소']
cnt = collections.Counter(w for m in msgs for w in WORDS if w in m)
cnt2 = collections.Counter(w for t in nostock for w in WORDS if w in t)
out['n_msgs'] = len(msgs)
out['n_nostock_replies'] = len(nostock)
out['missed_requested'] = cnt.most_common(15)
out['missed_nostock'] = cnt2.most_common(15)
out['nostock_examples'] = [t[:120] for t in nostock[:6]]

dem = json.loads(open(glob.glob('analysis/data/demand-*.jsonl')[0], encoding='utf-8').readline())['demand']
out['demand_food'] = sorted([(d['category'].split('>')[-1], d['skus'], d['median_price'], d['shelf_hours'])
                             for d in dem if d['kind'] == 'food'], key=lambda x: -x[1])[:10]
vil = json.loads(open(glob.glob('analysis/data/village-*.jsonl')[0], encoding='utf-8').readline())['village']
out['village'] = {k: vil.get(k) for k in ('day', 'weekday', 'part', 'weather', 'market_day', 'payday', 'households', 'wanting_to_come')}
out['village']['in_town'] = len(vil.get('in_town') or [])

fr = [json.loads(l) for l in open(glob.glob('analysis/data/forum-*.jsonl')[0], encoding='utf-8')]
out['forum_roles'] = dict(collections.Counter(p.get('role') for p in fr))
buyers = [p for p in fr if p.get('role') != 'shop']
out['forum_buyer_words'] = collections.Counter(w for p in buyers for w in WORDS if w in p['text']).most_common(12)
out['forum_buyer'] = [p['text'][:150] for p in buyers[:10]]
out['forum_complaints'] = [(p.get('author'), p['text'][:150]) for p in fr if re.search(r'불만|비싸|사기|안 왔|고장|환불|실망|최악|거짓|틀렸', p['text'])][:8]
out['forum_shop_prices'] = [(p['author'], p['text'][:150]) for p in fr if p.get('role') == 'shop' and re.search(r'\d[\d,]*\s*(크레딧|원)', p['text'])][:8]
held = collections.Counter()
for d in sup:
    if d.get('shop') == 'choo-chu':
        held[d['sku']] += len(d.get('units') or [])
out['our_held_skus'] = dict(held)
json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1)[:14000])
