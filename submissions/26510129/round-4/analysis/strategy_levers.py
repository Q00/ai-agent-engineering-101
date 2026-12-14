#!/usr/bin/env python3
"""Where can more sales and profit come from? Read-only.

    python analysis/strategy_levers.py <cache dir with ledger.json and catalog.json> [hours=48]

1. Market profit pool: every SKU other shops settled in the last H hours, per day: units, median sale price, median
   supply cost (ledger supply rows, all shops), profit per unit = price*.99 - 210 - cost, pool = units x profit.
2. What our customers asked for and got "지금 없습니다" / "다른 손님이 결제 중" (logs/talk.jsonl, last 24 h).
3. Checkout signature complaints (customer says our checkout is not signed by the shop's wallet), last 24 h: our
   quote just before, and whether the customer opened an order and with which shop it settled in the next 15 min.
4. Candidate products: market supply, sales and expiries in the last H hours, and how many of our customers asked.
5. Lost margin from the complaints, with our per-product margin per unit over 24 h.
Uses the ledger cache as is (run analysis/product_pnl.py first to refresh it). Made 12-05 18:30.
"""
import collections, json, re, statistics as st, sys, time

SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
H = float(sys.argv[2]) if len(sys.argv) > 2 else 48
NOW = time.time()
FAIL = ("거절", "거부", "확인되지", "아니라", "실패", "맞지")


def jl(path):
    out = []
    for x in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


LALL = [e for e in json.load(open(C + "/ledger.json", encoding="utf-8")) if e.get("round") == 4]
L = [e for e in LALL if e["ts"] - SKEW >= NOW - H * 3600]
cat = {i["sku"]: i for i in json.load(open(C + "/catalog.json", encoding="utf-8"))}
url2name = {e["data"]["url"].rstrip("/"): e["data"]["name"] for e in LALL
            if e["kind"] == "join" and e["data"].get("role") == "shop" and e["data"].get("url")}
shop_of = lambda d: url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
ours = {k for k, v in plan.items() if v.get("target")}

# 1. market profit pool
sold, shops, cost, sup, exp = (collections.defaultdict(list), collections.defaultdict(set), collections.defaultdict(list),
                               collections.Counter(), collections.Counter())
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku") and shop_of(d) != "jiseokkk":
        sold[d["sku"]].append(d["amount"])
        shops[d["sku"]].add(shop_of(d))
    if e["kind"] == "supply" and d.get("sku") and d.get("qty"):
        cost[d["sku"]] += [d["total"] / d["qty"]] * d["qty"]
        sup[d["sku"]] += d["qty"]
    if e["kind"] == "expire":
        for s in d.get("skus") or []:
            exp[s] += 1
rows = []
for k, v in sold.items():
    if len(v) >= 8 and cost[k]:
        m = st.median(v) * .99 - 210 - st.median(cost[k])
        rows.append((len(v) / H * 24, k, st.median(v), st.median(cost[k]), m, len(shops[k])))
rows.sort(key=lambda r: -r[0] * r[4])
print(f"## 1. market profit pool, other shops' settles, last {H:.0f} h, per day (* = we carry it)")
print("| units/day | profit/unit | pool/day | shops | median price | median cost | product | shelf h |")
print("|---:|---:|---:|---:|---:|---:|---|---:|")
for n, k, pm, cm, m, ns in rows[:25]:
    c = cat.get(k, {})
    print(f"| {n:.1f} | {m:,.0f} | {n * m:,.0f} | {ns} | {pm:,.0f} | {cm:,.0f} | {'*' if k in ours else ''}{c.get('name', '?')[:34]} ({k}) | {c.get('shelf_hours')} |")

# 2. asked and not served
talk = [x for x in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(x.get("from")) and x["ts"] >= NOW - 86400]
out, blk = collections.Counter(), collections.Counter()
for x in talk:
    for ln in str(x.get("reply")).split("\n"):
        m = re.match(r"(.+?): 지금 없습니다", ln)
        if m:
            out[m.group(1)[:16]] += 1
        m = re.match(r"(.+?): 다른 손님이 결제 중", ln)
        if m:
            blk[m.group(1)[:16]] += 1
print(f"\n## 2. last 24 h: {len(talk)} conversations from {len({x['from'] for x in talk})} customers")
print("'지금 없습니다' by item:", out.most_common(14))
print("'다른 손님이 결제 중' by item:", blk.most_common(6))

# 3. signature complaints
sales = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s["ledger_data"].get("buyer")
settled = {e["data"].get("order"): e for e in LALL if e["kind"] == "settle"}
orders = [e for e in LALL if e["kind"] == "order"]
sig = [x for x in talk if "서명" in str(x.get("text")) and any(w in str(x.get("text")) for w in FAIL)]
lost = collections.Counter()
print(f"\n## 3. checkout signature complaints, last 24 h: {len(sig)}")
for x in sig:
    who, t = x["from"], x["ts"]
    prev = [y for y in talk if y["from"] == who and y["ts"] < t]
    m = re.search(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)", str(prev[-1].get("reply")) if prev else "")
    paid = any(s["buyer"] == who and t - 60 <= s["t"] <= t + 3600 for s in sales)
    after = []
    for e in orders:
        if e["data"].get("buyer") == who and -120 <= (e["ts"] - SKEW) - t <= 900:
            s = settled.get(e["data"]["order"])
            after.append(f"{shop_of(s['data'])} {s['data'].get('sku') or 'sealed'} {s['data'].get('amount', '')}" if s else "order not settled")
    if m and not paid:
        lost[m.group(1).strip()] += 1
    print(f"- {time.strftime('%H:%M', time.localtime(t))} {who} | our quote: {m.group(1)[:12] + ' ' + m.group(2) + ' ' + m.group(3) if m else '-'} "
          f"| {'paid us within 1 h' if paid else 'not paid'} | orders in next 15 min: {after or 'none'}")

# 4. candidates
U = [u for u in jl(R4 + "/unmet_requests.jsonl") if u.get("at", 0) - SKEW >= NOW - 86400]
cands = {"G700ccf38": "450g", "G65142db1": "된장", "G045659e8": "생선", "Gee21123c": "김치", "G0746760c": "차", "G53c53244": "두유"}
print(f"\n## 4. candidate products, market last {H:.0f} h, and our customers who asked (unmet, 24 h)")
for k, kw in cands.items():
    asked = len({u["from"] for u in U if kw in str(u.get("word")) + str(u.get("text"))})
    print(f"- {cat.get(k, {}).get('name', k)[:34]} ({k}): supplied {sup[k]}, settled {len(sold[k])}, expired {exp[k]} "
          f"({100 * exp[k] / max(1, sup[k]):.0f}%), shelf {cat.get(k, {}).get('shelf_hours')} h; our customers asking '{kw}': {asked}")

# 5. lost margin from complaints
per = collections.defaultdict(list)
for s in sales:
    if s["t"] >= NOW - 86400:
        per[s["sku"]].append(s["cash_left"])
short2sku = {v["short"]: k for k, v in plan.items()}
tot = 0
for item, n in lost.items():
    sku = short2sku.get(item) or next((k for sh, k in short2sku.items() if item.startswith(sh) or sh.startswith(item)), None)
    unit = st.mean(per[sku]) if sku and per[sku] else 0
    tot += n * unit
    print(f"  lost {item}: {n} x {unit:,.0f}")
print(f"\n## 5. margin lost to unpaid signature complaints, last 24 h: {tot:,.0f}")
