#!/usr/bin/env python3
"""Quote -> paid by distinct customer, per plan product, last 72 h, with the last message of up to 6 unpaid customers
for weak products. Read-only.

    python analysis/quote_conversion.py > analysis/quote_conversion-$(date +%m%d-%H%M).txt

A quote = a talk.jsonl reply with "첨부한 결제서: <name> <grade>등급 <price>크레딧"; paid = the same customer (name part
of the buyer id) in logs/sales.jsonl for that sku in the window. Owner tests are left out. product_pnl.py counts
quotes, not customers, so repeat quotes to one customer look like lost sales there.
Made 12-06 20:50 for the per-product review ("품목별로 잘하는 부분과 부족한 부분").
"""
import json,re,time,collections
now=time.time(); t0=now-72*3600
plan=json.load(open('plan.json'))
short={k:v.get('short') for k,v in plan.items() if isinstance(v,dict)}
sales=[json.loads(l) for l in open('logs/sales.jsonl') if l.strip()]
paid=collections.defaultdict(set)
for s in sales:
    if s['ts']-395>=t0: paid[s['sku']].add((s['ledger_data'].get('buyer') or '').split('-')[0])
quoted=collections.defaultdict(lambda: collections.defaultdict(list))
for l in open('logs/talk.jsonl'):
    t=json.loads(l)
    if t['ts']<t0 or (t['from'] or '').startswith('owner'): continue
    m=re.search(r'첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧',t.get('reply') or '')
    if not m: continue
    for k,v in short.items():
        if v and m.group(1).startswith(v[:4]):
            quoted[k][t['from'].split('-')[0]].append((t['ts'],m.group(2),m.group(3),t['text'][:80]))
            break
for k,c in sorted(quoted.items(), key=lambda kv:-len(kv[1])):
    q=set(c); p=paid[k]&q
    nq=sum(len(v) for v in c.values())
    print(f"{short[k]:16} quotes {nq:4} customers {len(q):4} paid {len(p):4} ({len(p)/max(len(q),1):4.0%})  quotes/customer {nq/max(len(q),1):.1f}")
    if short[k].startswith(('흰우유','크리넥스','총각','다담','그릭요거트 450')):
        for who in list(q-p)[:6]:
            v=c[who]; print("    unpaid", who, len(v), v[-1][1], v[-1][2], '|', v[-1][3])
