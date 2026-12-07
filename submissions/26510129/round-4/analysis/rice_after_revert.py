#!/usr/bin/env python3
"""After the rice price went back to A 18,300 / B 17,900 (owner message 74, 12-07 08:37): did the sales come back?
Read-only (refreshes the ledger cache file).

    python analysis/rice_after_revert.py <ledger cache json> > analysis/rice_after_revert-1207-$(date +%H%M).txt

1. analysis/rice_stock_rate.py (B units) from 08:37 to now, and the same clock window on the three days before.
   Reference: 2.26/h with 2+ B on the shelf during the 18,400 test, 2.97/h baseline before it.
2. Rice checkouts sent since 08:37 -> paid within 20 min (our ledger settles), by grade and price.
3. The same window at four rivals: open rice settles by grade (count, median price), the last sale, stock now.
4. Our rice shelf now (last stock read with the rice group whole) and what became of the C units from the night.
Clocks: talk/react server time; sales.jsonl market time (server + 395 s); ledger market time (server + 457 s).
Made for the 12-07 17:53 scheduled check (report only).
"""
import collections, json, re, statistics, subprocess, sys, time, urllib.request

RICE, ME = "G08f8a849", "jiseokkk"
RIVALS = ["정직한 Daintlab마트", "yeonsong2", "SUNGJINHO", "아마-ZONE"]
C = sys.argv[1]
UA = {"user-agent": "market-study/1.0"}
P = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M"))
T0, NOW = P("2026-12-07 08:37"), time.time()
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
print(f"# rice after the price revert (08:37 -> {time.strftime('%H:%M')}, {(NOW - T0) / 3600:.1f} h), made {time.strftime('%m-%d %H:%M')}")

print("\n## 1. shelf-adjusted speed, B units (reference: test at 18,400 = 2.26/h with 2+ on the shelf, baseline 2.97/h)")
for k in (0, 3, 2, 1):
    a, b = T0 - k * 86400, NOW - k * 86400
    out = subprocess.run([sys.executable, "analysis/rice_stock_rate.py", fmt(a), "now" if k == 0 else fmt(b), "B"],
                         capture_output=True, text=True, timeout=300).stdout.strip().splitlines()
    print("\n".join(out[-4:]))

L = json.load(open(C))
while True:
    page = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", headers=UA), timeout=90))
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
L4 = [r for r in L if r.get("round") == 4]
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
W = [r for r in L4 if r["ts"] - 457 >= T0 - 120]
orders = {r["data"]["order"]: r["data"].get("buyer") for r in W if r["kind"] == "order"}
paid = collections.defaultdict(list)
for r in W:
    if r["kind"] == "settle" and shop(r["data"]) == ME:
        paid[r["data"].get("buyer") or orders.get(r["data"].get("order"))].append(r["ts"] - 457)

print("\n## 2. rice checkouts since 08:37 -> paid within 20 min (distinct customer-hours; the last 5 min left out)")
Q = re.compile(r"첨부한 결제서: 새청무 쌀 5kg ([ABC])등급 ([\d,]+)크레딧")
quoted = collections.defaultdict(dict)
for l in open("logs/talk.jsonl", encoding="utf-8"):
    t = json.loads(l)
    if not (T0 <= t["ts"] < NOW - 300) or "owner-test" in str(t.get("from")):
        continue
    m = Q.search(t.get("reply") or "")
    if m:
        quoted[(m.group(1), m.group(2))].setdefault((t["from"], int(t["ts"] // 3600)), t["ts"])
tq = tp = 0
for k, v in sorted(quoted.items()):
    p = sum(1 for (c, _), ts in v.items() if any(ts - 120 <= x <= ts + 1200 for x in paid.get(c, [])))
    tq += len(v); tp += p
    print(f"  {k[0]} {k[1]}: quoted {len(v)}, paid {p} ({p / len(v):.0%})")
print(f"  all: quoted {tq}, paid {tp} ({tp / max(tq, 1):.0%}); {tp / ((NOW - T0) / 3600):.2f} paid an hour")

print("\n## 3. rivals, open rice settles in the same window")
stock = {s["name"]: s["stock"].get(RICE, 0) for s in json.load(urllib.request.urlopen(urllib.request.Request(
    "https://market.ourolabs.ai/api/shops", headers=UA), timeout=60))["shops"]}
for name in RIVALS:
    rows = [(r["ts"] - 457, r["data"].get("grade"), int(r["data"]["amount"])) for r in W
            if r["kind"] == "settle" and r["data"].get("item") == RICE and shop(r["data"]) == name and r["data"].get("amount") and r["ts"] - 457 >= T0]
    by = collections.defaultdict(list)
    for t, g, a in rows:
        by[g].append(a)
    last3 = [r for r in rows if r[0] >= NOW - 3 * 3600]
    print(f"  {name}: {len(rows)} sold ({len(rows) / ((NOW - T0) / 3600):.2f}/h; last 3 h {len(last3)}); "
          + "; ".join(f"{g} n{len(v)} median {statistics.median(v):,.0f}" for g, v in sorted(by.items()))
          + (f"; last {rows[-1][1]} {rows[-1][2]:,} at {hm(rows[-1][0])}" if rows else "") + f"; stock now {stock.get(name, 0)}")
ours = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
ours = [s for s in ours if s["sku"] == RICE and s["ts"] - 395 >= T0]
print(f"  jiseokkk (sales.jsonl, lags): {len(ours)} sold ({len(ours) / ((NOW - T0) / 3600):.2f}/h); "
      + str(collections.Counter((s["ledger_data"].get("grade"), s["price"]) for s in ours).most_common()) + f"; stock now {stock.get(ME, 0)}")

print("\n## 4. our rice shelf now and the C units")
for l in reversed(open("logs/react.jsonl", encoding="utf-8").read().splitlines()[-3000:]):
    if '"shop_ops_read"' not in l or RICE not in l:
        continue
    d = json.loads(l); o = d.get("observation") or ""
    ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])", "hours_left": ([0-9.]+), "cost": (\d+)\}' % RICE, o))
    if ms and '{"sku": "G' in o[ms[-1].end():] or o.rstrip().endswith("}"):
        print(f"  stock read {hm(d['ts'])}: " + ", ".join(f"{m.group(1)} {float(m.group(2)):.0f} h left (cost {int(m.group(3)):,})" for m in ms))
        for m in ms:
            if m.group(1) == "C":
                print(f"    C unit expires about {hm(d['ts'] + float(m.group(2)) * 3600)}")
        break
csold = [s for s in ours if s["ledger_data"].get("grade") == "C"]
call = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
c_since_night = [s for s in call if s["sku"] == RICE and s["ledger_data"].get("grade") == "C" and s["ts"] - 395 >= P("2026-12-07 02:41")]
print(f"  C sold since the night backup began (02:41): {len(c_since_night)} "
      + str([(hm(s['ts'] - 395), s['price'], s['price'] - (s.get('unit_cost') or 0) - (s.get('shop_fee') or 0)) for s in c_since_night]))
plan = json.load(open("plan.json"))[RICE]
print(f"  plan: target {plan.get('target')}, buy {plan.get('buy')}, price {plan.get('price')}, min_hours {plan.get('min_hours')}")
