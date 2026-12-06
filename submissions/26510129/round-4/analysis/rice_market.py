#!/usr/bin/env python3
"""Market picture of 새청무 쌀 5kg (G08f8a849): prices, volume, supply cost, shops, buyers. Read-only, standard library.

    python analysis/rice_market.py <ledger cache json> [days=6] > analysis/rice_market-$(date +%m%d-%H%M).txt

Run analysis/shop_watch.py (or anything that refreshes the cache) first; this script only reads the cache.
Open settle rows show sku, grade and price; sealed rows ("private") hide them, and ours are sealed, so our sales come
from logs/sales.jsonl. Supply rows are never sealed, so rice bought per shop is the volume measure that also covers
sealed shops. Unit cost = supply total / qty of the row that delivered the unit (storage included); a unit's grade is
known only once it is sold on an open row (or by us). Times are KST (ledger ts minus 395 s).
Made 12-06 20:40 when the user asked "시장 쌀 가격을 분석해줘" during the rice +500 test (owner message 66).
"""
import collections, json, statistics, sys, time

RICE, ME, SKEW = "G08f8a849", "jiseokkk", 395
L = json.load(open(sys.argv[1]))
DAYS = int(sys.argv[2]) if len(sys.argv) > 2 else 6
now = L[-1]["ts"]
kst = lambda t: time.localtime(t - SKEW)
day = lambda t: time.strftime("%m-%d", kst(t))
med = lambda v: statistics.median(v) if v else 0
u2n = {r["data"]["url"]: r["data"]["name"] for r in L if r["kind"] == "join" and r["data"].get("role") == "shop"}
shop = lambda d: u2n.get(d.get("shop"), d.get("shop"))

cost, supplied_at, supply = {}, {}, []                 # supply rows of rice: (ts, shop, qty, unit cost)
for r in L:
    d = r["data"]
    if r["kind"] == "supply" and d.get("sku") == RICE:
        q = max(1, d.get("qty", 1))
        supply.append((r["ts"], shop(d), q, d["total"] / q))
        for u in d.get("units", []):
            cost[u], supplied_at[u] = d["total"] / q, r["ts"]
sales = []                                              # (ts, shop, price, grade, buyer, unit)
for r in L:
    d = r["data"]
    if r["kind"] == "settle" and d.get("sku") == RICE and shop(d) != ME:
        sales.append((r["ts"], shop(d), d["amount"], d.get("grade"), d.get("buyer"), d.get("unit")))
for line in open("logs/sales.jsonl", encoding="utf-8"):
    try:
        s = json.loads(line)
    except ValueError:
        continue
    if s.get("sku") == RICE:
        ld = s["ledger_data"]
        sales.append((s["ts"], ME, s["price"], ld.get("grade"), ld.get("buyer"), s.get("unit")))
        cost.setdefault(s.get("unit"), s.get("unit_cost"))
sales.sort()
sealed24 = collections.Counter(shop(r["data"]) for r in L if r["kind"] == "settle" and not r["data"].get("sku")
                               and r["ts"] > now - 86400)
t0 = now - DAYS * 86400
band = lambda p: "<13K" if p < 13000 else "13-16K" if p < 16000 else "16-18K" if p < 18000 else ">=18K"
BANDS = ["<13K", "13-16K", "16-18K", ">=18K"]
print(f"새청무 쌀 5kg market, ledger to {time.strftime('%m-%d %H:%M', kst(now))} KST, list price 20,900, shelf 720 h")
print("our sales from logs/sales.jsonl (sealed on the ledger); others from open settle rows only\n")

print("## 1. by day: rice sold (open rows + ours) | median price | price bands | rice bought by all shops | median unit cost")
print("   day    sold  ours  median   " + "  ".join(f"{b:>6}" for b in BANDS) + "   bought  shops  cost")
for dd in sorted({day(t) for t, *_ in sales if t >= t0}):
    v = [x for x in sales if day(x[0]) == dd]
    sp = [x for x in supply if day(x[0]) == dd]
    bc = collections.Counter(band(p) for _, _, p, *_ in v)
    print(f"   {dd}  {len(v):4}  {sum(1 for x in v if x[1] == ME):4}  {med([x[2] for x in v]):7,.0f}   "
          + "  ".join(f"{bc[b]:6}" for b in BANDS)
          + f"   {sum(q for *_, q, _ in sp):6}  {len({s for _, s, _, _ in sp}):5}  {med([c for *_, c in sp]):6,.0f}")

print("\n## 2. last 24 h by shop: rice bought (all, sealed shops too) | rice sold on open rows | price by grade median (min-max)"
      " | sealed sales of any item | median hours in stock")
b24 = collections.Counter()
for t, s, q, _ in supply:
    if t > now - 86400:
        b24[s] += q
s24 = collections.defaultdict(list)
for x in sales:
    if x[0] > now - 86400:
        s24[x[1]].append(x)
tot = sum(b24.values())
for s in sorted(set(b24) | set(s24), key=lambda s: -(b24[s] + len(s24[s]))):
    v = s24[s]
    g = collections.defaultdict(list)
    for x in v:
        g[x[3]].append(x[2])
    gs = ", ".join(f"{k} {med(p):,.0f} ({min(p):,}-{max(p):,}) x{len(p)}" for k, p in sorted(g.items(), key=lambda kv: str(kv[0])))
    hs = [(x[0] - supplied_at[x[5]]) / 3600 for x in v if x[5] in supplied_at]
    print(f"   {s[:22]:22} bought {b24[s]:3} ({b24[s] / max(tot, 1):4.0%})  sold {len(v):3}  {gs or '-'}"
          f"  | sealed {sealed24.get(s, 0)}  | {med(hs):.1f} h")

print("\n## 3. unit cost by grade (sold units of the last 72 h, any shop): median, quartiles; our fee rate")
cg = collections.defaultdict(list)
for t, s, p, g, b, u in sales:
    if t > now - 3 * 86400 and cost.get(u):
        cg[g].append(cost[u])
for g, v in sorted(cg.items(), key=lambda kv: str(kv[0])):
    q = statistics.quantiles(v, n=4) if len(v) > 3 else [min(v), med(v), max(v)]
    print(f"   {g}: n {len(v):3}  median {med(v):7,.0f}  quartiles {q[0]:7,.0f} - {q[2]:7,.0f}")
fees = [(s["shop_fee"], s["price"]) for s in map(json.loads, filter(str.strip, open("logs/sales.jsonl", encoding="utf-8")))
        if s.get("sku") == RICE and s["ts"] > now - 3 * 86400]
if fees:
    print(f"   our fee on rice: {sum(f for f, _ in fees) / sum(p for _, p in fees):.2%} of price")

print("\n## 4. price ladder, last 72 h: units sold per price band and grade, and share of each band sold by us")
lad = collections.defaultdict(collections.Counter)
for t, s, p, g, b, u in sales:
    if t > now - 3 * 86400:
        lad[band(p)][g] += 1
        lad[band(p)]["ours" if s == ME else "others"] += 1
for b in BANDS:
    c = lad[b]
    n = c["ours"] + c["others"]
    print(f"   {b:7} {n:4} sold  grades A {c['A']:3} B {c['B']:3} C {c['C']:3}  ours {c['ours']:3} ({c['ours'] / max(n, 1):4.0%})")

print("\n## 5. buyers, last 72 h: do rice buyers shop around?")
by = collections.defaultdict(list)
for t, s, p, g, b, u in sales:
    if t > now - 3 * 86400 and b:
        by[b].append((t, s, p))
multi = {b: v for b, v in by.items() if len({s for _, s, _ in v}) > 1}
ours_b = {b for b, v in by.items() if any(s == ME for _, s, _ in v)}
print(f"   {len(by)} buyers, {sum(1 for v in by.values() if len(v) > 1)} bought rice more than once, {len(multi)} from more than one shop;"
      f" {len(ours_b)} bought from us, {len(ours_b & set(multi))} of them also elsewhere")
for b in sorted(ours_b & set(multi), key=lambda b: by[b][0][0])[:15]:
    print("   " + b[:12] + ": " + " -> ".join(f"{time.strftime('%d %H:%M', kst(t))} {s[:10]} {p:,}" for t, s, p in by[b]))

print("\n## 6. hour of day (KST), last 72 h: rice sold per hour, all shops (open rows + ours) | ours")
hh, ho = collections.Counter(), collections.Counter()
for t, s, *_ in sales:
    if t > now - 3 * 86400:
        hh[kst(t).tm_hour] += 1
        ho[kst(t).tm_hour] += s == ME
print("   " + " ".join(f"{h:02}:{hh[h] / 3:4.1f}|{ho[h] / 3:3.1f}" for h in range(24)))

print("\n## 7. latest price per shop (last open sale or ours, any time in the window)")
last = {}
for x in sales:
    if x[0] >= t0:
        last[(x[1], x[3])] = x
for (s, g), x in sorted(last.items(), key=lambda kv: -kv[1][2]):
    if x[0] > now - 86400:
        print(f"   {s[:22]:22} {g}  {x[2]:7,}  at {time.strftime('%m-%d %H:%M', kst(x[0]))}")
