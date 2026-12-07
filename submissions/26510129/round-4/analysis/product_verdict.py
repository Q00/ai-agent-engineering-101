#!/usr/bin/env python3
"""24 h verdict on owner message 67 (12-06 21:00: eggs target 4 -> 5, kimchi 2 -> 1, tofu and 된장 0, tissue A
19,900 -> 18,900 and target 3 -> 2). Read-only (uses the ledger cache as it is).

    python analysis/product_verdict.py <ledger cache json> > analysis/product_verdict-1207-$(date +%H%M).txt

Per product, 24 h after against the 24 h before and the 72 h baseline a day: units sold and what they left
(sales.jsonl: price - unit_cost - shop_fee), sales below cost, our expire rows (ledger), stock reads with 0 units,
customers answered "지금 없습니다", supply quotes bought / declined by reason (window_buyer observations).
Rules set 12-06 21:00: tissue <= 3 sold -> A back to 19,900; eggs any expiry or sale below cost -> target 4;
kimchi under 3 a day and 5+ "not in stock" answers -> target 2; tofu / 된장: check only.
"""
import collections, json, re, sys, time

T = time.mktime(time.strptime("2026-12-06 21:00", "%Y-%m-%d %H:%M"))
NOW = min(time.time(), T + 86400)
SK = {"계란": "Gab7c8b3d", "크리넥스": "Ge7c7a1f6", "총각김치": "G02f9f99c", "된장": "G65142db1"}
plan = json.load(open("plan.json"))
for k, v in plan.items():
    if isinstance(v, dict) and "두부" in str(v.get("short")):
        SK["두부"] = k
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
left = lambda s: s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
L4 = [r for r in json.load(open(sys.argv[1])) if r.get("round") == 4 and r["ts"] - 457 >= T - 86400]
mine = {r["data"]["url"].rstrip("/") for r in json.load(open(sys.argv[1])) if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("name") == "jiseokkk"}
exp = [r for r in L4 if r["kind"] == "expire" and (r["data"].get("shop") in ("jiseokkk",) or (r["data"].get("shop") or "").rstrip("/") in mine)]
talk = [json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip()]
reads, buys = [], []
SUP = re.compile(r'\{"sku": "(G[0-9a-f]+)", "short": "[^"]*", "grade": "([ABC])", "cost": (\d+), "hours_left": (?:[0-9.]+|null)(?:, "why": "([^"]*)")?\}')
for l in open("logs/react.jsonl", encoding="utf-8"):
    if '"shop_ops_read"' not in l and '"window_buyer"' not in l:
        continue
    try:
        d = json.loads(l)
    except ValueError:
        continue
    if d["ts"] < T - 86400:
        continue
    o = d.get("observation") or ""
    if d.get("action") == "shop_ops_read":
        try:
            reads.append((d["ts"], collections.Counter(u.get("sku") for u in json.loads(o)["result"]["stock"])))
        except (ValueError, KeyError, TypeError):
            pass
    elif d.get("action") == "window_buyer":
        head, _, tail = o.partition('"declined"')
        buys.append((d["ts"], SUP.findall(head), SUP.findall(tail)))
print(f"# message 67 verdict, after = {hm(T)} -> {hm(NOW)} ({(NOW - T) / 3600:.1f} h), before = the 24 h up to {hm(T)}; made {time.strftime('%m-%d %H:%M')}")
print(f"sales.jsonl reaches {hm(max(s['ts'] for s in sales) - 395)}")
for name, sku in SK.items():
    p = plan.get(sku, {})
    print(f"\n## {name} ({p.get('short')}): plan now target {p.get('target')} price {p.get('price')} buy {p.get('buy')} min_hours {p.get('min_hours')}")
    for lab, a, b in (("before 24 h", T - 86400, T), ("after", T, NOW)):
        rows = [s for s in sales if s["sku"] == sku and a <= s["ts"] - 395 < b]
        below = [s for s in rows if left(s) < 0]
        ex = [r for r in exp if a <= r["ts"] - 457 < b and sku in json.dumps(r["data"])]
        rd = [c for t, c in reads if a <= t < b]
        zero = sum(1 for c in rd if c.get(sku, 0) == 0) / len(rd) if rd else float("nan")
        nn = {(t["from"], int(t["ts"] // 3600)) for t in talk if a <= t["ts"] < b and (str(p.get("short")) + ": 지금 없습니다") in (t.get("reply") or "")}
        bq = collections.Counter(); why = collections.Counter()
        for t, bo, de in buys:
            if a <= t < b:
                for s_, g, c, w in bo:
                    if s_ == sku: bq[g] += 1
                for s_, g, c, w in de:
                    if s_ == sku: why[(g, w)] += 1
        h = (b - a) / 3600
        print(f"  {lab:<11}: sold {len(rows):3d} ({len(rows) / h * 24:5.1f}/day) {dict(collections.Counter((s['ledger_data'].get('grade'), s['price']) for s in rows).most_common(4))}, "
              f"left {sum(map(left, rows)):8,.0f}; below cost {len(below)} ({sum(map(left, below)):,.0f}); expired {len(ex)}; "
              f"shelf at 0 in {zero:.0%} of {len(rd)} reads; told 'none' {len(nn)}; bought {dict(bq)}; declined {dict(why.most_common(5))}")
    for s in sales:
        if s["sku"] == sku and T <= s["ts"] - 395 < NOW and left(s) < 0:
            print(f"    below cost: {hm(s['ts'] - 395)} grade {s['ledger_data'].get('grade')} price {s['price']:,} cost {s.get('unit_cost'):,} left {left(s):,.0f}")
print("\n## our expire rows since the message: " + (", ".join(f"{hm(r['ts'] - 457)} {r['data'].get('skus')} cost {r['data'].get('cost')}" for r in exp if r["ts"] - 457 >= T) or "none"))
