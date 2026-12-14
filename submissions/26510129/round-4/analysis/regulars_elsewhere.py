#!/usr/bin/env python3
"""Did our regulars go elsewhere when the 3% stopped? Read-only.

    python analysis/regulars_elsewhere.py <cache dir with ledger.json>

A regular in a period = a buyer whose first purchase from us came before the period started (logs/sales.jsonl).
Per period: their purchases from us, their open (not sealed) purchases at other shops in the public ledger, the part of
those that are SKUs in our plan.json, and our share = ours / (ours + theirs elsewhere of our SKUs).
Sealed sales at other shops hide the buyer, so "elsewhere" is a lower bound; the share compares periods, it is not a
true market share. Made 12-06 08:50 for the morning check after the 3% was turned off (12-06 00:06:16, v25).
"""
import json, sys, time

SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
ts = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))
L = [e for e in json.load(open(C + "/ledger.json", encoding="utf-8")) if e.get("round") == 4 and e.get("kind") == "settle"]
open_rows = [e for e in L if (e.get("data") or {}).get("buyer")]
sales = []
for line in open(R4 + "/logs/sales.jsonl", encoding="utf-8"):
    try:
        s = json.loads(line)
    except ValueError:
        continue
    s["t"], s["b"] = s["ts"] - SKEW, s["ledger_data"].get("buyer")
    sales.append(s)
ours = set(json.load(open(R4 + "/plan.json", encoding="utf-8")))
my_urls = {s["ledger_data"].get("shop") for s in sales if s["ledger_data"].get("shop")}
first = {}
for s in sorted(sales, key=lambda s: s["t"]):
    first.setdefault(s["b"], s["t"])
END = L[-1]["ts"] - SKEW
P = [("ON1", ts("2026-12-03 00:26:42"), ts("2026-12-04 21:48:00")), ("OFF", ts("2026-12-04 21:48:00"), ts("2026-12-05 08:30:02")),
     ("ON2", ts("2026-12-05 08:30:02"), ts("2026-12-06 00:06:16")), ("OFF2", ts("2026-12-06 00:06:16"), END)]
print(f"ledger to {time.strftime('%m-%d %H:%M', time.localtime(END))}\n")
print("| period | hours | regulars known | their buys from us /h | their open buys elsewhere /h | of our SKUs /h | our share of their buys of our SKUs |")
print("|---|---:|---:|---:|---:|---:|---:|")
for name, a, b in P:
    h = (b - a) / 3600
    regs = {k for k, v in first.items() if v < a}
    away = [e for e in open_rows if a <= e["ts"] - SKEW < b and e["data"].get("buyer") in regs and e["data"].get("shop") not in my_urls]
    same = [e for e in away if e["data"].get("sku") in ours]
    mine = [s for s in sales if a <= s["t"] < b and s["b"] in regs]
    print(f"| {name} | {h:.1f} | {len(regs)} | {len(mine) / h:.1f} | {len(away) / h:.1f} | {len(same) / h:.1f} | "
          f"{100 * len(mine) / max(1, len(mine) + len(same)):.1f}% |")
