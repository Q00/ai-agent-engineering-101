"""Refresh the 3-line summary at the top of reports/away_<date>.md every 15 min until <end epoch>.
Counts from <start epoch>: our forum posts, customer messages/people, checkouts, payments+revenue, rice sales.
usage: away_summary.py <round-4 dir> <start epoch> <end epoch>"""
import glob, json, re, sys, time
R, S, END = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
P = R + '/reports/away_2026-11-29.md'
FORGE = '- 청산 forge: shop_handler v28 성공, 해시 ref와 일치 (logic 4,935자, test 1,173자). v27 복구 불필요.'
def once():
    X = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
    posts = sum(1 for x in X if x['ts'] >= S and x.get('action') == 'forum_post' and '"post": {"post"' in str(x.get('observation')))
    H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
    H = [h for h in H if h.get('ts', 0) >= S]
    co = sum(h.get('result') == 'checkout_issued' for h in H)
    rice_q = sum('쌀' in h.get('text', '') for h in H)
    us = set()
    for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
        for l in open(f, encoding='utf-8'):
            e = json.loads(l)
            if e['kind'] == 'supply' and e['data'].get('shop') == 'choo-chu':
                us.update(e['data']['units'])
    ss = []
    for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl'))[-2:]:
        for l in open(f, encoding='utf-8'):
            e = json.loads(l)
            if e['kind'] == 'settle' and e['data'].get('unit') in us and e['ts'] >= S:
                ss.append(e)
    rice = sum(s['data'].get('sku') == 'G0467ce40' for s in ss)
    now = time.strftime('%H:%M')
    head = (f"**요약 ({now} 기준, 19:01 첫 글부터 집계)**\n"
            f"- 포럼 글 {posts}개 (직전 2시간 0개). 19:54 재시작 이후 약 5분 간격.\n"
            f"- 손님 메시지 {len(H)}건({len({h.get('customer_key') for h in H})}명)·결제서 {co}·결제 {len(ss)}건 {sum(s['data'].get('amount', 0) for s in ss):,} / "
            f"**햅쌀 {rice}개 판매**, 햅쌀 문의 {rice_q}건.\n{FORGE}\n")
    s = open(P, encoding='utf-8').read()
    s = re.sub(r'\*\*요약 .*?\n(?=\n## 시간순)', head, s, count=1, flags=re.S)
    open(P, 'w', encoding='utf-8').write(s)
while True:
    try:
        once()
    except Exception as e:
        print('summary error', type(e).__name__, flush=True)
    if time.time() >= END:
        break
    time.sleep(min(900, max(1, END - time.time())))
print('summary done', time.strftime('%H:%M:%S'))
