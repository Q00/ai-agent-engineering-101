#!/usr/bin/env python3
"""Rice (새청무 5kg) sales per hour by how much rice we had on the shelf, for a time window. Read-only.

    python analysis/rice_stock_rate.py <from YYYY-MM-DD HH:MM> <to YYYY-MM-DD HH:MM | now> [grades=ABC]

Shelf level comes from the agent's shop_ops_read observations in logs/react.jsonl (stock list at market time); sales
from logs/sales.jsonl. Gaps over 30 min between observations are skipped. "rate at 2+" is the price-only measure: it
leaves out the time when an empty or one-unit shelf (no B rice at the window) capped sales. Made 12-06 22:45 when the
rice target went 5 -> 8 during the +500 price test, so the test can still be judged on hours with stock.
12-07 02:35: units are counted with a regex on the raw log line (the kit cuts long observations at 2,000 characters, which
made json parsing skip them), and an optional grades filter: "B" counts only B units, for when C backup units sit on
the shelf (they are quoted only when no B is left, so they should not count as "rice on the shelf" for the price test).
"""
import datetime, json, re, sys, time

RICE, SKEW = "G08f8a849", 395
p = lambda s: time.time() + SKEW if s == "now" else datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp() + SKEW
t0, t1 = p(sys.argv[1]), p(sys.argv[2])
GRADES = sys.argv[3] if len(sys.argv) > 3 else "ABC"
UNIT = re.compile(r'\\"sku\\": \\"%s\\", \\"grade\\": \\"([ABC])\\"' % RICE)
NOW = re.compile(r'\\"market_now\\": ([0-9.]+)')
obs = []
for line in open("logs/react.jsonl", encoding="utf-8"):
    if '"shop_ops_read"' not in line:
        continue
    m = NOW.search(line)
    if m:
        obs.append((float(m[1]), sum(1 for g in UNIT.findall(line) if g in GRADES)))
obs.sort()
sales = [json.loads(l)["ts"] for l in open("logs/sales.jsonl", encoding="utf-8") if l.strip() and json.loads(l)["sku"] == RICE]
dur, cnt = {"0": 0, "1": 0, "2+": 0}, {"0": 0, "1": 0, "2+": 0}
for (a, n), (b, _) in zip(obs, obs[1:]):
    if b - a > 1800 or b <= t0 or a >= t1:
        continue
    a2, b2 = max(a, t0), min(b, t1)
    k = "0" if n == 0 else "1" if n == 1 else "2+"
    dur[k] += b2 - a2
    cnt[k] += sum(1 for s in sales if a2 <= s < b2)
tot = sum(dur.values()) or 1
print(f"{sys.argv[1]} -> {sys.argv[2]}: {tot / 3600:.1f} h observed, {sum(cnt.values())} rice sold")
for k in dur:
    print(f"  shelf {k:>2}: {dur[k] / tot:5.1%} of time, {cnt[k]:3} sold, {cnt[k] / (dur[k] / 3600) if dur[k] else 0:.2f}/h")
