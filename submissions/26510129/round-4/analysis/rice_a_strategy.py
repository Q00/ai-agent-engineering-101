#!/usr/bin/env python3
"""If we stocked A-grade 새청무 쌀, which rule earns the most? Read-only (uses the ledger cache as it is).

    python analysis/rice_a_strategy.py <ledger cache json> [hours=72] > analysis/rice_a_strategy-$(date +%m%d-%H%M).txt

1. Per grade: supply cost quantiles (window_buyer quotes, bought and declined), what a sale left (sales.jsonl:
   price - unit_cost - shop_fee), checkout -> paid rate (talk.jsonl quote, sales within 20 min), and the product of the
   two = credits per customer who gets that grade quoted.
2. Rice-asking customers today by the grade they were quoted -> paid (ledger settles, 20 min).
3. Windows: B on the shelf at the last stock read before each supply window; rice quotes drawn per window by the
   number of units bought (a bought unit frees the next draw after ~12 s, a declined one blocks the SKU for 125 s).
4. Replay of the declined A quotes: how many A units each rule would have bought (always / only when B <= 1 at the
   window), for several A cost limits, and what they would have left at 18,300.
5. A-grade rice on the market, 24 h: shop, price, count (open settle rows).
Clocks: talk/react server time; sales.jsonl and ledger market time (server + SKEW).
Made 12-07 15:0x for the user's "A를 받아서 판다고 한다면 어떤 전략 ... 무조건 이익을 극대화하는 방향으로" (report only).
"""
import collections, json, re, statistics, sys, time

RICE, ME, SKEW, PRICE_A, FEE = "G08f8a849", "jiseokkk", 395, 18300, 393
C, HOURS = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 72
NOW = time.time()
T0 = NOW - HOURS * 3600
DAY0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d", time.localtime(NOW)) + " 00:00", "%Y-%m-%d %H:%M"))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
q = lambda v, p: sorted(v)[min(len(v) - 1, int(len(v) * p))]

print(f"# A-grade rice strategy study, last {HOURS:.0f} h, made {time.strftime('%m-%d %H:%M')}")

# ---- window_buyer calls and stock reads
pat = re.compile(r'\{"sku": "%s", "short": "[^"]*", "grade": "([ABC])", "cost": (\d+)' % RICE)
calls, reads = [], []
for l in open("logs/react.jsonl", encoding="utf-8"):
    if '"window_buyer"' not in l and '"shop_ops_read"' not in l:
        continue
    try:
        d = json.loads(l)
    except ValueError:
        continue
    if d["ts"] < T0:
        continue
    o = d.get("observation") or ""
    if d.get("action") == "window_buyer":
        head, _, tail = o.partition('"declined"')
        calls.append((d["ts"], [(g, int(c)) for g, c in pat.findall(head)], [(g, int(c)) for g, c in pat.findall(tail)]))
    elif d.get("action") == "shop_ops_read":
        ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])"' % RICE, o))
        whole = o.rstrip().endswith("}") or (ms and '{"sku": "G' in o[ms[-1].end():]) or (not ms and len(o) < 1990)
        if whole and '"stock"' in o:
            g = [m.group(1) for m in ms]
            reads.append((d["ts"], g.count("A"), g.count("B"), g.count("C")))
wins, cur = [], []
for c in calls:
    if cur and c[0] - cur[-1][0] > 420:
        wins.append(cur); cur = []
    cur.append(c)
if cur:
    wins.append(cur)

# ---- 1. per grade
sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
rice = [s for s in sales if s["sku"] == RICE]
left = lambda s: s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
talk = [json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip()]
Q = re.compile(r"첨부한 결제서: 새청무 쌀 5kg ([ABC])등급 ([\d,]+)크레딧")
paid_s = collections.defaultdict(list)
for s in rice:
    paid_s[s["ledger_data"].get("buyer") or ""].append(s["ts"] - SKEW)
last_sale = max(s["ts"] - SKEW for s in rice)
quoted = collections.defaultdict(dict)
for t in talk:
    m = Q.search(t.get("reply") or "")
    if m and t["ts"] < last_sale - 1200:
        quoted[(m.group(1), int(m.group(2).replace(",", "")))].setdefault((t["from"], int(t["ts"] // 3600)), t["ts"])
cost = collections.defaultdict(list)
for ts, b, dc in calls:
    for g, c in b + dc:
        cost[g].append(c)
n = sum(len(v) for v in cost.values())
print("\n## 1. per grade: supply cost, what a sale left, checkout -> paid, credits per quoted customer")
price_now = {"A": 18300, "B": 17900, "C": 15300}
per_customer = {}
for g in "ABC":
    v = cost[g]
    k = (g, price_now[g]); qd = quoted.get(k, {})
    p = sum(1 for (c, _), t in qd.items() if any(t - 60 <= x <= t + 1200 for x in paid_s.get(c, [])))
    conv = p / len(qd) if qd else float("nan")
    rows = [s for s in rice if s["ledger_data"].get("grade") == g and s["price"] == price_now[g]]
    now_left = price_now[g] - FEE - statistics.median(v)
    per_customer[g] = conv * now_left
    print(f"{g}: {len(v)} quotes ({len(v) / n:.0%}); cost p10 {q(v, .1):,} p25 {q(v, .25):,} median {statistics.median(v):,.0f} p75 {q(v, .75):,} p90 {q(v, .9):,}; "
          f"at {price_now[g]:,}: {len(rows)} sold in the round (left {statistics.mean(map(left, rows)):,.0f} each, {hm(rows[0]['ts'] - SKEW)} .. {hm(rows[-1]['ts'] - SKEW)}), "
          f"checkout -> paid {p}/{len(qd)} = {conv:.0%}; at today's median cost a sale leaves {now_left:,.0f} -> {conv * now_left:,.0f} per quoted customer")
A = sorted(cost["A"])
print("A cost limit -> share of A quotes under it, mean left per sale at 18,300, per quoted customer (82%):")
LIMITS = (12200, 12600, 13000, 13400, 14000, 16077)
for x in LIMITS:
    u = [c for c in A if c <= x]
    print(f"  <= {x:,}: {len(u) / len(A):.0%} of A quotes, left {PRICE_A - FEE - statistics.mean(u):,.0f}, per customer {0.82 * (PRICE_A - FEE - statistics.mean(u)):,.0f}"
          f"  (B per customer {per_customer['B']:,.0f}, C {per_customer['C']:,.0f})")

# ---- 2. today's rice-asking customers
L = json.load(open(C))
L4 = [r for r in L if r.get("round") == 4]
mine = {r["data"]["url"].rstrip("/") for r in L4 if r["kind"] == "join" and r["data"].get("name") == ME}
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
orders = {r["data"]["order"]: r["data"].get("buyer") for r in L4 if r["kind"] == "order"}
paid = collections.defaultdict(list)
for r in L4:
    d = r["data"]
    if r["kind"] == "settle" and (d.get("shop") or "").rstrip("/") in mine:
        paid[d.get("buyer") or orders.get(d.get("order"))].append(r["ts"] - 457)
edge = L4[-1]["ts"] - 457 - 900
W = re.compile(r"쌀|새청무|햅쌀|백미")
QA = re.compile(r"첨부한 결제서: ([^\n]*?) ([ABC])등급 ([\d,]+)크레딧")
print(f"\n## 2. rice-asking customers -> what they were quoted -> paid within 20 min (ledger to {hm(edge + 900)})")
for name, a, b in (("12-05", DAY0 - 2 * 86400, DAY0 - 86400), ("12-06", DAY0 - 86400, DAY0), ("today", DAY0, NOW), ("today 12:00+", DAY0 + 12 * 3600, NOW)):
    seen = {}
    for t in talk:
        if not (a <= t["ts"] < min(b, edge)) or not W.search(t.get("text", "")):
            continue
        rep = t.get("reply") or ""; m = QA.search(rep)
        kind = m.group(2) if m and "새청무" in m.group(1) else ("none" if "새청무 쌀 5kg: " in rep else "other")
        key = (t["from"], int(t["ts"] // 1800))
        if key not in seen or kind in "ABC":
            seen[key] = (t["ts"], kind)
    res, pay = collections.Counter(), collections.Counter()
    for (c, _), (ts, kind) in seen.items():
        res[kind] += 1; pay[kind] += any(ts - 60 <= x <= ts + 1200 for x in paid.get(c, []))
    h = (min(b, edge) - a) / 3600
    print(f"{name}: {sum(res[k] for k in ('A', 'B', 'C', 'none'))} customers in {h:.1f} h ({sum(res[k] for k in ('A', 'B', 'C', 'none')) / h:.2f}/h); "
          + "; ".join(f"{k} quoted {res[k]} paid {pay[k]}" for k in ("A", "B", "C") if res[k]) + f"; told 'none' {res['none']} (paid {pay['none']})")

# ---- 3. windows
def shelf_before(ts):
    r = [x for x in reads if ts - 900 <= x[0] <= ts]
    return r[-1] if r else None

print("\n## 3. supply windows")
byb = collections.defaultdict(list)
for w in wins:
    nb = sum(len(b) for _, b, _ in w)
    byb[min(nb, 3)].append(nb + sum(len(dc) for _, _, dc in w))
print("rice quotes drawn per window by rice units bought in it: " + "; ".join(f"{k}{'+' if k == 3 else ''} bought: {statistics.mean(v):.2f} quotes (n{len(v)})" for k, v in sorted(byb.items())))
for name, ws in (("today", [w for w in wins if w[0][0] >= DAY0]), (f"{HOURS:.0f} h", wins)):
    lv = collections.Counter(); known = 0
    for w in ws:
        s = shelf_before(w[0][0])
        if s:
            known += 1; lv[min(s[2], 3)] += 1
    nq = sum(len(b) + len(dc) for w in ws for _, b, dc in w)
    nB = sum(1 for w in ws for _, b, _ in w for g, _ in b if g == "B")
    print(f"{name}: {len(ws)} windows, {nq / len(ws):.2f} rice quotes and {nB / len(ws):.2f} B bought per window; B on the shelf at the window "
          f"(known for {known}): " + ", ".join(f"{k}{'+' if k == 3 else ''}: {lv[k]} ({lv[k] / known:.0%})" for k in sorted(lv)))

# ---- 4. replay
print("\n## 4. replay of declined A quotes (one unit per quote; extra draws a bought unit would free are NOT counted)")
bshare = len(cost["B"]) / n
for name, ws in (("today", [w for w in wins if w[0][0] >= DAY0]), (f"{HOURS:.0f} h", wins)):
    span = (NOW - max(ws[0][0][0], T0)) / 86400
    print(f"{name} ({span:.2f} days):")
    for x in LIMITS[:-1]:
        for rule in ("always", "B<=1", "B=0"):
            got = []
            for w in ws:
                s = shelf_before(w[0][0])
                if rule != "always" and (not s or s[2] > (1 if rule == "B<=1" else 0)):
                    continue
                seen_q = set()
                for _, b, dc in w:
                    for g, c in dc:
                        if g == "A" and c <= x and c not in seen_q:
                            seen_q.add(c); got.append(c)
            if got:
                lf = PRICE_A - FEE - statistics.mean(got)
                print(f"  A <= {x:,}, {rule:<6}: {len(got):3d} A = {len(got) / span:5.1f}/day, left {lf:,.0f} each -> {len(got) / span * lf:8,.0f}/day if every one sells as an extra sale; "
                      f"extra B from the freed draws ~{len(got) / span * bshare:4.1f}/day")

# ---- 5. market
print("\n## 5. A-grade rice on the market, last 24 h (open settle rows)")
by = collections.defaultdict(list)
for r in L4:
    d = r["data"]
    if r["kind"] == "settle" and d.get("item") == RICE and d.get("grade") == "A" and d.get("amount") and r["ts"] >= L4[-1]["ts"] - 86400:
        by[u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))].append(int(d["amount"]))
for s, v in sorted(by.items(), key=lambda x: -statistics.median(x[1])):
    print(f"{s[:22]:<22} n{len(v):3d} median {statistics.median(v):7,.0f} max {max(v):,}")
allp = [a for v in by.values() for a in v]
print(f"all shops: {len(allp)} A sales, {sum(a >= 18300 for a in allp)} at 18,300 or more, {sum(a >= 17000 for a in allp)} at 17,000 or more")
