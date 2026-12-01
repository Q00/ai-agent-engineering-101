"""quote -> reply pairs after a time: what quote said vs what the agent sent. usage: quote_check.py <round-4 dir> <HH:MM:SS>"""
import json, sys, time
R = sys.argv[1]
T = time.mktime(time.strptime(time.strftime('%Y-%m-%d ') + sys.argv[2], '%Y-%m-%d %H:%M:%S'))
M = json.load(open(R + '/analysis/data/market_median.json'))
X = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()]
X = [x for x in X if x.get('ts', 0) >= T]
hm = lambda t: time.strftime('%H:%M:%S', time.localtime(t))
n = 0
for i, x in enumerate(X):
    if x.get('action') != 'quote':
        continue
    n += 1
    try:
        q = json.loads(x['observation'])['result']
    except Exception:
        q = {'raw': str(x.get('observation'))[:200]}
    rep = next((y for y in X[i + 1:i + 4] if y.get('action') == 'reply'), None)
    med = M.get(q.get('sku'), [0, 0]) if q.get('sku') else [0, 0]
    sent = (rep or {}).get('args', {}).get('text', '') if rep else ''
    passed_price = bool(q.get('price')) and f"{q['price']:,}" in sent
    passed_name = bool(q.get('name')) and q['name'][:8] in sent
    print(f"\n[{n}] {hm(x['ts'])} customer: {x['args'].get('customer_key')} | asked: {str(x['args'].get('query'))[:110]}")
    print(f"    quote: ok={q.get('ok')} {q.get('name', '')[:30]} {q.get('grade', '')} price={q.get('price')} | median={med[0]} (n {med[1]})" + ('  ABOVE MEDIAN' if q.get('price') and med[0] and med[1] > 4 and q['price'] > med[0] else ''))
    print(f"    reply ({hm(rep['ts']) if rep else '-'}, {str((rep or {}).get('observation'))[:20]}): {sent[:200]}")
    print(f"    passed on quote's product: {passed_name} | price: {passed_price}")
print('\nquote calls since', sys.argv[2], ':', n)
