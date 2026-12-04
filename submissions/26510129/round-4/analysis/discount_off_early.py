#!/usr/bin/env python3
"""First hours after the regulars' 3% went off (shop_handler v21, 12-04 21:48:14 server time). Read-only.

    python analysis/discount_off_early.py

Our sales, cash left, checkouts paid within 7 min (regulars / first-time) and distinct visitors from OFF until now,
against the same length just before (v20) and the same clock hours 1-3 days earlier. Then the customers who were told
"다음 구매부터 3%" under v20 and came back after OFF.
"""
import json, re, time
SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]


def jl(p):
    o = []
    for x in open(p, encoding="utf-8"):
        try:
            o.append(json.loads(x))
        except ValueError:
            pass
    return o


OFF = time.mktime(time.strptime("2026-12-04 21:48:14", "%Y-%m-%d %H:%M:%S"))
V20 = time.mktime(time.strptime("2026-12-03 00:26:42", "%Y-%m-%d %H:%M:%S"))
sales = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s["ledger_data"].get("buyer")
first = {}
for s in sales:
    first.setdefault(s["buyer"], s["t"])
talk = [r for r in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(r.get("from"))]
now = time.time()


def win(a, b, label):
    co = [x for x in talk if a <= x["ts"] < b and "첨부한 결제서" in str(x.get("reply"))]
    res = {}
    for reg in (True, False):
        g = [x for x in co if (first.get(x["from"], 9e18) < x["ts"]) == reg]
        p = sum(any(s["buyer"] == x["from"] and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales) for x in g)
        res[reg] = (p, len(g))
    W = [s for s in sales if a <= s["t"] < b]
    h = (b - a) / 3600
    print(f"{label}: {h:.1f} h, sales {len(W)} ({len(W) / h:.1f}/h), cash left {sum(s['cash_left'] for s in W) / h:,.0f}/h, "
          f"regulars paid {res[True][0]}/{res[True][1]}, first-time paid {res[False][0]}/{res[False][1]}, "
          f"distinct visitors {len(set(x['from'] for x in talk if a <= x['ts'] < b)) / h:.1f}/h")


D = now - OFF
print(f"now {time.strftime('%m-%d %H:%M', time.localtime(now))} server time\n")
win(OFF, now, "after OFF (v21)")
win(OFF - D, OFF, "same length before (v20)")
for d in (1, 2, 3):
    win(OFF - d * 86400, now - d * 86400, f"same clock {d} day(s) earlier" + (" (v19)" if OFF - d * 86400 < V20 else " (v20)"))
told = {}
for x in talk:
    if V20 <= x["ts"] < OFF and "다음 구매부터" in str(x.get("reply")):
        told.setdefault(x["from"], x["ts"])
back = [x for x in talk if x["ts"] >= OFF and x["from"] in told]
who = sorted(set(x["from"] for x in back))
paid = [w for w in who if any(s["buyer"] == w and s["t"] >= OFF for s in sales)]
print(f"\ntold '다음 구매부터 3%' under v20: {len(told)} customers; came back after OFF: {len(who)}; paid after OFF: {len(paid)}")
for x in talk:
    if x["ts"] >= OFF and re.search(r"할인|3%", str(x.get("text"))):
        print("asked about a discount:", time.strftime('%H:%M', time.localtime(x["ts"])), x["from"], str(x.get("text"))[:100].replace("\n", " "))
