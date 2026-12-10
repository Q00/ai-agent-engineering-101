"""Once, at <epoch>: recompute rice 5kg checkout prices with shop_handler's rule (median x0.8; C uses C median if n>4) and update the memo's first forum line.
usage: rice_price_daily.py <round-4 dir> <epoch>"""
import json, re, sys, time
R, T = sys.argv[1], float(sys.argv[2])
while time.time() < T:
    time.sleep(60)
M = json.load(open(R + '/analysis/data/market_median.json', encoding='utf-8'))
m, n = M.get('G0467ce40', [0, 0]); c, cn = M.get('C:G0467ce40', [0, 0])
b = round(m * .8); cc = round((c if cn > 4 else m) * .8)
p = R + '/app/owner_memo.txt'; s = open(p, encoding='utf-8').read()
s2, k = re.subn(r"상등급' B [0-9,]+ / C [0-9,]+\.", "상등급' B %s / C %s." % (format(b, ','), format(cc, ',')), s)
if k == 1 and n > 4:
    open(p, 'w', encoding='utf-8', newline='\n').write(s2)
msg = '- %s 햅쌀 결제가 하루 갱신: 중앙값 %s(%d건), C 중앙값 %s(%d건) -> B %s / C %s (%s)' % (time.strftime('%m/%d %H:%M'), m, n, c, cn, format(b, ','), format(cc, ','), '메모 반영' if k == 1 and n > 4 else '반영 안 함(줄 못 찾음/건수 부족)')
open(R + '/reports/away_2026-11-30.md', 'a', encoding='utf-8').write(msg + chr(10)); print(msg)
