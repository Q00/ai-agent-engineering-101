"""Hourly away report section for choo-chu. Prints markdown for the window [start, end)."""
import json, glob, re, collections, datetime as D, time, sys, statistics as st, urllib.request
R = sys.argv[1]; start = float(sys.argv[2]); end = float(sys.argv[3]) if len(sys.argv) > 3 else time.time()
K = D.timezone(D.timedelta(hours=9))
hm = lambda t: D.datetime.fromtimestamp(t, K).strftime('%H:%M')
T15 = D.datetime(2026, 11, 26, 15, 0, tzinfo=K).timestamp()
RULE = D.datetime(2026, 11, 26, 18, 26, 42, tzinfo=K).timestamp()
cat = {x['sku']: x for x in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
M = json.load(open(R + '/analysis/data/market_median.json'))
L = []
for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')): L += [json.loads(l) for l in open(f, encoding='utf-8')]
seen = set(); L = [e for e in L if not (e['seq'] in seen or seen.add(e['seq']))]
uc, us = {}, {}
for e in L:
    if e['kind'] == 'supply':
        for u in e['data']['units']: uc[u] = e['data']['total'] / max(1, e['data']['qty']); us[u] = e['data']['shop']
ours = [(e['ts'], e['data']) for e in L if e['kind'] == 'settle' and us.get(e['data'].get('unit')) == 'choo-chu']
exps = [(e['ts'], e['data']) for e in L if e['kind'] == 'expire' and e['data']['shop'] == 'choo-chu']
sup = [(e['ts'], e['data']) for e in L if e['kind'] == 'supply' and e['data']['shop'] == 'choo-chu']
H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()]
H = [r for r in H if start <= (r.get('ts') or 0) < end]
RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
RXw = [r for r in RX if start <= (r.get('ts') or 0) < end]
out = []
p = out.append
p(f"\n## {hm(start)}~{hm(end)} 보고 (작성 {D.datetime.now(K).strftime('%H:%M')}, 시장 원장 마지막 {hm(L[-1]['ts'])})\n")
iss = [r for r in H if r['result'] == 'checkout_issued']
med = lambda s: M.get(s, [0, 0])
imm = [r for r in iss if med(r.get('sku'))[0] and r.get('price') and r['price'] < .5 * med(r['sku'])[0]]
sold = {d['unit']: (t, d) for t, d in ours}
conv = [r for r in iss if r.get('unit') in sold and sold[r['unit']][1]['buyer'] == r['customer_key'] and sold[r['unit']][0] >= r['ts']]
ratios = [r['price'] / med(r['sku'])[0] for r in iss if r.get('price') and med(r.get('sku'))[0] and med(r['sku'])[1] > 4]
share = (len(imm) / len(iss)) if iss else 0
res = collections.Counter(r['result'] for r in H)
alerts = []
if iss and share >= .5: alerts.append(f'결제서 임박품 비율 {share:.0%} (50% 이상)')
# unanswered defers (no LLM reply within 30 min)
defers = [r for r in H if r['result'].startswith('defer')]
replies = [r for r in RX if r.get('action') == 'reply']
late = [r for r in defers if r['ts'] < time.time() - 1800 and not any(r['ts'] <= x['ts'] <= r['ts'] + 1800 for x in replies)]
if late: alerts.append(f'30분 넘게 답 없는 손님 메시지 {len(late)}건 (첫 {hm(late[0]["ts"])})')
errs = [r for r in RXw if r.get('action') not in ('sleep', 'app_owner_memo', 'write_note') and re.search(r'"ok": false|error|Error|Traceback', str(r.get('observation', ''))[:300])]
run_err = 0; mx = 0
for r in RXw:
    if r.get('action') in ('sleep', 'app_owner_memo', 'write_note', 'reply'): continue
    bad = bool(re.search(r'Traceback|"ok": false, "error"|failed', str(r.get('observation', ''))[:300]))
    run_err = run_err + 1 if bad else 0; mx = max(mx, run_err)
if mx >= 3: alerts.append(f'도구 실행 연속 실패 {mx}회')
if alerts:
    p('**긴급:** ' + ' / '.join(alerts) + '\n')
p('**결제서 (이 구간)**\n')
p('| 항목 | 값 |\n|---|---|')
p(f"| 손님 메시지 | {len(H)} (발급 {res['checkout_issued']}, 재사용 {res['checkout_reused']}, 거절 {res['defer_stop']}, 매칭 없음 {res['defer_nomatch']}, 조건 불일치 {res['defer_cond']}) |")
p(f"| 결제서 중 임박품 (가격 < 중앙값×0.5) | {len(imm)} / {len(iss)} ({share:.0%}) |")
p(f"| 결제로 이어진 결제서 | {len(conv)} |")
p(f"| 결제서 가격 / 중앙값 (중앙값) | {st.median(ratios):.2f} (n {len(ratios)}) |" if ratios else "| 결제서 가격 / 중앙값 | — |")
w = [(t, d) for t, d in ours if start <= t < end]
p(f"| 이 구간 판매 | {len(w)}건, {sum(d['amount'] for t, d in w):,}크레딧, 가격/중앙값 {st.median([d['amount'] / med(d['sku'])[0] for t, d in w if med(d['sku'])[0]]):.2f} |" if w else "| 이 구간 판매 | 0건 |")
for t, d in w: p(f"|  · {hm(t)} | {cat[d['sku']]['name'][:16]} {d['grade']} {d['amount']:,} (원가 {round(uc.get(d['unit'], 0)):,}) |")
ex = [(t, d) for t, d in exps if start <= t < end]
c = collections.Counter(cat[s]['name'][:12] for t, d in ex for s in d['skus'])
p(f"| 이 구간 만료 | {sum(len(d['units']) for t, d in ex)}개, 원가 {sum(d['cost'] for t, d in ex):,} {('(' + ', '.join(f'{k} {v}' for k, v in c.most_common()) + ')') if c else ''} |")
# sales table since 15:00
try:
    dd = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/shops', headers={'user-agent': 'x'}), timeout=30))
    dd = dd if isinstance(dd, list) else dd.get('shops'); stock = [s for s in dd if s.get('name') == 'choo-chu'][0]['stock']
except Exception:
    stock = {}
p('\n**판매 현황 (오늘 15:00 이후)**\n')
p('| 품목 | 산 개수 | 팔린 개수 | 평균 판매가 | 시장 중앙값 (48h 건수) | 남은 개수 |\n|---|---|---|---|---|---|')
bq = collections.Counter(); sq = collections.Counter(); sa = collections.defaultdict(list)
for t, d in sup:
    if t >= T15: bq[d['sku']] += d['qty']
for t, d in ours:
    if t >= T15: sq[d['sku']] += 1; sa[d['sku']].append(d['amount'])
for s in sorted(set(bq) | set(sq), key=lambda s: (-sq[s], -bq[s])):
    m = med(s); avg = round(sum(sa[s]) / len(sa[s])) if sa[s] else None
    p(f"| {cat[s]['name'][:16]} | {bq[s]} | {sq[s]} | {format(avg, ',') if avg else '—'} | {m[0]:,} ({m[1]}) | {stock.get(s, 0)} |")
T0 = D.datetime(2026, 11, 26, 0, 0, tzinfo=K).timestamp()
for lab, t0 in (('11/26 15:00 이후', T15), ('새 규칙 이후 (11/26 18:26)', RULE), ('11/26 00:00 이후', T0)):
    so = [(t, d) for t, d in ours if t >= t0]; rev = sum(d['amount'] for t, d in so); fee = sum(d.get('shop_fee', 0) for t, d in so); cogs = sum(uc.get(d['unit'], 0) for t, d in so)
    exx = [(t, d) for t, d in exps if t >= t0]
    p(f"- {lab}: 판매 {len(so)}건, 매출 {rev:,}, 대략 이익 {round(rev - fee - cogs):+,}, 매입 {sum(d['total'] for t, d in sup if t >= t0):,}, 만료 {sum(len(d['units']) for t, d in exx)}개 원가 {sum(d['cost'] for t, d in exx):,}")
p(f"- 재고 {sum(stock.values()) if stock else '?'}개")
print('\n'.join(out))
print('@@ALERT@@' + ('|'.join(alerts) if alerts else ''))
