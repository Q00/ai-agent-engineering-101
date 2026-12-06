"""24 h after the shop_handler forge that added 'buy에 choo-chu만' to checkout replies: signature-failure complaints
vs the 24 h before, per checkout issued. Appends to reports/away_2026-11-30.md.
usage: sig24.py <round-4 dir> <forge epoch>"""
import json, re, sys, time
R, F = sys.argv[1], float(sys.argv[2])
W = 24 * 3600
while time.time() < F + W + 120:
    time.sleep(120)
hm = lambda t: time.strftime('%m/%d %H:%M', time.localtime(t))
H = [x for x in (json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()) if x.get('ts')]
sig = lambda t: bool(re.search('서명', t) and re.search('아니|확인되지|확인이 안|실패|안 됩|안 되|않', t))
out = ['', f'## {hm(time.time())} 결제서 답장 buy 안내 forge 뒤 24시간: 서명 실패 불만 비교 (forge {hm(F)})']
for lab, lo, hi in (('전', F - W, F), ('후', F, F + W)):
    h = [x for x in H if lo <= x['ts'] < hi]
    s = [x for x in h if sig(x.get('text', ''))]
    iss = sum(x.get('result') == 'checkout_issued' for x in h)
    out.append(f'- {lab} {hm(lo)}~{hm(hi)[6:]}: 서명 실패 불만 {len(s)}건({len({x.get("customer_key") for x in s})}명) / 결제서 {iss}장 = {100 * len(s) / iss if iss else 0:.1f}%')
    for x in s[:6]:
        out.append(f'    {hm(x["ts"])} {x.get("text", "")[:110]}')
open(R + '/reports/away_2026-11-30.md', 'a', encoding='utf-8').write('\n'.join(out) + '\n')
print('\n'.join(out))
