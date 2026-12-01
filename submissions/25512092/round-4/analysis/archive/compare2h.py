"""Before/after window comparison for the forum change. usage: compare2h.py <round-4 dir> <apply epoch> <hours>
Waits until apply + hours, then prints counts for [apply-hours, apply) and [apply, apply+hours)."""
import glob, json, sys, time
R, A, HRS = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
W = HRS * 3600
while time.time() < A + W + 90:
    time.sleep(30)
hm = lambda t: time.strftime('%m/%d %H:%M', time.localtime(t))
us = set()
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'supply' and e['data'].get('shop') == 'choo-chu':
            us.update(e['data']['units'])
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
X = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
posts, sales = [], []
for f in sorted(glob.glob(R + '/analysis/data/forum-*.jsonl'))[-2:]:
    for l in open(f, encoding='utf-8'):
        p = json.loads(l)
        if p.get('author') == 'choo-chu':
            posts.append(p)
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl'))[-2:]:
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'settle' and e['data'].get('unit') in us:
            sales.append(e)
for name, lo, hi in (('before', A - W, A), ('after', A, A + W)):
    h = [x for x in H if lo <= x.get('ts', 0) < hi]
    ps = [p for p in posts if lo <= p['ts'] < hi]
    ss = [s for s in sales if lo <= s['ts'] < hi]
    fp = [x for x in X if lo <= x.get('ts', 0) < hi and x.get('action') == 'forum_post']
    print(f"{name} {hm(lo)}-{hm(hi)}: posts {len(ps)} (forum_post calls {len(fp)}, ok {sum('\"ok\": true, \"result\": {\"ok\": true' in str(x.get('observation')) for x in fp)}) | "
          f"customer msgs {len(h)} ({len({x.get('customer_key') for x in h})} people) | checkouts {sum(x.get('result') == 'checkout_issued' for x in h)} | "
          f"paid {len(ss)} revenue {sum(s['data'].get('amount', 0) for s in ss):,} | rice msgs {sum('쌀' in x.get('text', '') for x in h)} | "
          f"rice paid {sum(s['data'].get('sku') == 'G0467ce40' for s in ss)}")
    for s in ss:
        d = s['data']
        print(f"    sale {hm(s['ts'])} {d.get('name', '')[:24]} {d.get('grade')} {d.get('amount'):,}")
print('our posts after (first 3):')
for p in [p for p in posts if A <= p['ts'] < A + W][:3]:
    print(' ', hm(p['ts']), len(p['text']), 'chars |', p['text'][:240].replace('\n', ' / '))
