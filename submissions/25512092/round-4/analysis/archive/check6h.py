"""6 hours after a shop_handler forge: rice inquiries, no-matches, checkouts, payments, vs the 6 hours before.
usage: check6h.py <round-4 dir> <forge epoch>"""
import collections, glob, json, re, sys, time
R, F = sys.argv[1], float(sys.argv[2])
W = 6 * 3600
while time.time() < F + W + 90:
    time.sleep(60)
hm = lambda t: time.strftime('%m/%d %H:%M', time.localtime(t))
X = '떡|국수|과자|누룽|빵|고추장|약과|부각|탕수|현미|찹쌀|좁쌀|잡곡|보리|귀리|곤약|흑미|햇반|쌀밥|밀쌀|파로|홍국|쌀엿|쌀눈'
rice = lambda t: bool(re.search('쌀', re.sub('[가-힣]*(' + X + ')[가-힣]*', ' ', t)))
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
us = set()
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'supply' and e['data'].get('shop') == 'choo-chu':
            us.update(e['data']['units'])
ss = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl'))[-3:]:
    for l in open(f, encoding='utf-8'):
        e = json.loads(l)
        if e['kind'] == 'settle' and e['data'].get('unit') in us:
            ss.append(e)
for name, lo, hi in (('before', F - W, F), ('after', F, F + W)):
    h = [x for x in H if lo <= (x.get('ts') or 0) < hi]
    rq = [x for x in h if rice(x.get('text', ''))]
    s = [x for x in ss if lo <= x['ts'] < hi]
    print(f"{name} {hm(lo)}-{hm(hi)[6:]}: msgs {len(h)} | no match {sum(x.get('result') == 'defer_nomatch' for x in h)} | checkouts {sum(x.get('result') == 'checkout_issued' for x in h)} | "
          f"paid {len(s)} rev {sum(x['data'].get('amount', 0) for x in s):,}")
    print(f"   rice msgs {len(rq)} ({len({x.get('customer_key') for x in rq})} people): {dict(collections.Counter(x.get('result') for x in rq))} | rice checkouts {sum(x.get('result') == 'checkout_issued' and x.get('sku') == 'G0467ce40' for x in h)} | rice paid {sum(x['data'].get('sku') == 'G0467ce40' for x in s)}")
    for x in s:
        print(f"     sale {hm(x['ts'])} {x['data'].get('name', '')[:24]} {x['data'].get('grade')} {x['data'].get('amount', 0):,}")
    for x in rq:
        if x.get('result') != 'checkout_issued':
            print(f"     rice {x.get('result')} {hm(x['ts'])} | {x.get('text', '')[:110]}")
