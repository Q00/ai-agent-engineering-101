#!/usr/bin/env python3
"""Would buying 새청무 쌀 at grade B only empty the shelf? Read-only; uses the shop's own logs.

    python3 analysis/rice_b_only.py [hours, default 48]

1. From logs/react.jsonl (window_buyer results): the grade of every rice unit the supply window offered, its cost,
   and how often a second, different unit could be drawn in the same window.
2. From logs/sales.jsonl: when a sack at A or B was sold (every such sale is taken as one customer who wants a sack)
   and what it left after cost and fee.
3. Replay: the same windows and the same customers, but the buyer keeps `target` sacks of the grades in `buy`; the
   grade of each draw is random with the shares measured in 1. A customer who finds no A or B sack is a lost sale.
   2,000 runs per setting.

Limits: the customers are the ones who bought, so demand that the real shelf already missed is not in it; a sack at
grade C on the shelf (sold to a customer when nothing else is left) is ignored, which makes the lost sales look worse
than they would be.
"""
import collections, json, os, random, statistics, sys, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOURS = float(sys.argv[1]) if len(sys.argv) > 1 else 48
RICE = "G08f8a849"
PRICE = {18300: "A", 17900: "B", 15300: "C"}
now = time.time()
since = now - HOURS * 3600

runs = []
for line in open(os.path.join(HERE, "logs", "react.jsonl"), encoding="utf-8"):
    if '"window_buyer"' not in line:
        continue
    try:
        d = json.loads(line)
    except ValueError:
        continue
    if d.get("action") != "window_buyer" or d.get("ts", 0) < since:
        continue
    o = d.get("observation")
    if isinstance(o, str):
        try:
            o = json.loads(o)          # observations longer than 2,000 characters are cut and do not parse
        except ValueError:
            continue
    r = (o or {}).get("result") or {}
    if "bought" in r:
        runs.append((d["ts"], r))

windows, cur = [], []
for ts, r in runs:
    if cur and ts - cur[-1][0] > 300:
        windows.append(cur)
        cur = []
    cur.append((ts, r))
if cur:
    windows.append(cur)

draws, costs, second = collections.Counter(), collections.defaultdict(list), [0, 0]
for w in windows:
    seen = []
    for ts, r in w:
        for kind in ("bought", "declined"):
            for u in r.get(kind, []):
                key = (u.get("grade"), u.get("cost"))
                if u.get("sku") == RICE and key not in seen:   # the same quote asked again returns the same unit
                    seen.append(key)
                    draws[u["grade"]] += 1
                    costs[u["grade"]].append(u["cost"])
    still = (w[-1][1].get("still_needed") or {}).get(RICE, 0)
    if seen and (len(seen) >= 2 or still > 0):               # the window needed more than its first draw
        second[0] += 1
        second[1] += len(seen) >= 2
total = sum(draws.values())
share = {g: draws[g] / total for g in "ABC"}
p_second = second[1] / second[0] if second[0] else 1.0

sales = [json.loads(l) for l in open(os.path.join(HERE, "logs", "sales.jsonl"), encoding="utf-8") if l.strip()]
rice = [x for x in sales if x["sku"] == RICE and x["ts"] >= since]
left = {g: statistics.mean([x["cash_left"] for x in rice if PRICE.get(x["price"]) == g] or [0]) for g in "AB"}
demand = sorted(x["ts"] for x in rice if PRICE.get(x["price"]) in ("A", "B"))
opens = [w[0][0] + 60 for w in windows]                       # the first call comes about a minute before the window

print(f"last {HOURS:.0f} h: {len(windows)} supply windows, {total} different rice units offered")
for g in "ABC":
    if costs[g]:
        print(f"  grade {g}: {draws[g]:3d} ({share[g]:.0%}), cost {min(costs[g]):,} - {max(costs[g]):,}, mean {statistics.mean(costs[g]):,.0f}")
print(f"  a second unit in the same window when one was still needed: {second[1]} of {second[0]} windows")
print(f"sold at A or B: {len(demand)} sacks ({len(demand) * 24 / HOURS:.1f} a day); left per sack after cost and fee: "
      f"A {left['A']:,.0f}, B {left['B']:,.0f}")


def replay(buy, target, seed):
    rnd = random.Random(seed)
    shelf, lost, sold = ["B"] * min(4, target), 0, collections.Counter()
    for t, kind in sorted([(t, "w") for t in opens] + [(t, "s") for t in demand]):
        if kind == "s":
            if shelf:
                shelf.sort()
                sold[shelf.pop(0)] += 1
            else:
                lost += 1
            continue
        for i in range(2):
            if len(shelf) >= target or (i == 1 and rnd.random() > p_second):
                break
            g = rnd.choices("ABC", [share["A"], share["B"], share["C"]])[0]
            if g in buy:
                shelf.append(g)
    return lost, sum(sold[g] * left[g] for g in sold)


print("\nreplay of the same customers (per day):")
print("  buy  target  lost sales (mean / worst 5%)  left after cost and fee (mean / worst 5%)")
for buy, target in (("AB", 4), ("B", 4), ("B", 5), ("B", 6)):
    res = [replay(buy, target, s) for s in range(2000)]
    lost = sorted(r[0] * 24 / HOURS for r in res)
    money = sorted(r[1] * 24 / HOURS for r in res)
    print(f"  {buy:3s}  {target}       {statistics.mean(lost):4.2f} / {lost[int(.95 * len(lost))]:3.1f}"
          f"                   {statistics.mean(money):9,.0f} / {money[int(.05 * len(money))]:9,.0f}")
