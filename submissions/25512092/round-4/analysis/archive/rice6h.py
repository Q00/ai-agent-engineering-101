"""6 h after the memo rice-line change: rice msgs, exact-name msgs, rice checkouts/payments, vs 6 h before. Appends to the away log.
usage: rice6h.py <round-4 dir> <change epoch>"""
import glob, json, re, sys, time
R, T = sys.argv[1], float(sys.argv[2]); W = 6 * 3600
while time.time() < T + W + 120:
    time.sleep(60)
hm = lambda t: time.strftime('%m/%d %H:%M', time.localtime(t))
X = '떡|국수|과자|누룽|빵|고추장|약과|부각|탕수|현미|찹쌀|좁쌀|잡곡|보리|귀리|곤약|흑미|햇반|쌀밥|밀쌀|파로|홍국|쌀엿|쌀눈'
rice = lambda t: bool(re.search('쌀', re.sub('[가-힣]*(' + X + ')[가-힣]*', ' ', t)))
exact = lambda t: '씻어나온쌀' in t.replace(' ', '') and '5kg' in t.replace(' ', '').lower()
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
L = [json.loads(l) for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')) for l in open(f, encoding='utf-8')]
us = {u for e in L if e['kind'] == 'supply' and e['data'].get('shop') == 'choo-chu' for u in e['data']['units']}
ss = [e for e in L if e['kind'] == 'settle' and e['data'].get('unit') in us]
RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
posts = [x for x in RX if x.get('action') == 'forum_post' and '"post": {"post"' in str(x.get('observation')) and x['ts'] >= T]
out = ['', '## %s 포럼 햅쌀 줄(정확한 이름+결제가) 바꾼 뒤 6시간 점검 (변경 %s)' % (hm(time.time()), hm(T))]
if posts:
    out.append('- 첫 새 글 %s: %s' % (hm(posts[0]['ts']), str(posts[0].get('args', {}).get('text', ''))[:240].replace(chr(10), ' / ')))
    out.append('- 새 이름 들어간 글 %d / %d' % (sum('씻어나온쌀 5kg 상등급' in str(p.get('args')) for p in posts), len(posts)))
for name, lo, hi in (('전 6시간', T - W, T), ('후 6시간', T, T + W)):
    h = [x for x in H if lo <= (x.get('ts') or 0) < hi and x.get('text')]
    rq = [x for x in h if rice(x['text'])]
    ex = [x for x in rq if exact(x['text'])]
    s = [x for x in ss if lo <= x['ts'] < hi and x['data'].get('sku') == 'G0467ce40']
    out.append('- %s: 손님 메시지 %d, 쌀 문의 %d(%d명), 정확한 이름 %d, 쌀5kg 결제서 %d, no match %d, 쌀5kg 결제 %d (%s)' % (
        name, len(h), len(rq), len({x.get('customer_key') for x in rq}), len(ex),
        sum(x.get('result') == 'checkout_issued' and x.get('sku') == 'G0467ce40' for x in rq),
        sum(x.get('result') == 'defer_nomatch' for x in rq), len(s),
        ', '.join('%s %s %s' % (hm(x['ts'])[6:], x['data'].get('grade'), format(x['data'].get('amount', 0), ',')) for x in s) or '-'))
    if name == '후 6시간':
        for x in rq:
            out.append('    %s %s %s | %s' % (hm(x['ts'])[6:], x.get('result'), x.get('price') or '', x['text'][:100]))
txt = chr(10).join(out)
open(R + '/reports/away_2026-11-30.md', 'a', encoding='utf-8').write(txt + chr(10))
print(txt)
