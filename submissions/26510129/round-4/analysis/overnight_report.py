#!/usr/bin/env python3
"""Overnight report for the round-4 shop: wallets by hour, sales and buys by hour, window_buyer v8 effect, 소화우유,
night incidents, goal distance. Read-only (refreshes the ledger cache file only).

    python analysis/overnight_report.py <ledger cache json> "<from YYYY-mm-dd HH:MM>" > analysis/overnight-1207-$(date +%H%M).txt

Clocks: wallet_watch, react and talk ts are server time; sales.jsonl and ledger ts are market time (server + 395 s).
Made 12-07 07:55 for the morning report the user asked for at 01:0x ("밤 사이 자금 현황 모니터링 해서 보고해줘").
"""
import collections, json, re, sys, time, urllib.request

SKEW, ME, RICE, LACTO = 395, "jiseokkk", "G08f8a849", "G0011e806"
MID_WALLET = 8851278  # 00:00 12-07, from analysis/midnight_check-1207-0009.txt
WATCH = ["jiseokkk", "yeonsong2", "정직한 Daintlab마트", "SUNGJINHO", "yms979", "Kiro Select 가구·가전"]
UA = {"user-agent": "market-study/1.0"}
C, T0 = sys.argv[1], time.mktime(time.strptime(sys.argv[2], "%Y-%m-%d %H:%M"))
NOW = time.time()
hm = lambda t: time.strftime("%H:%M", time.localtime(t))
hr = lambda t: time.strftime("%H", time.localtime(t))
plan = json.load(open("plan.json"))
short = {k: v.get("short", k) for k, v in plan.items() if isinstance(v, dict)}


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai" + p, headers=UA), timeout=90))


print(f"# overnight {hm(T0)} -> {hm(NOW)} ({time.strftime('%m-%d', time.localtime(T0))}), made {time.strftime('%m-%d %H:%M')}")

# 1) wallets by hour
rows = [json.loads(l) for l in open("analysis/wallet_watch-1206.jsonl") if l.strip()]
rows = [r for r in rows if r["ts"] >= T0 - 600]
print("\n## 1. wallets by hour (wallet_watch, nearest row to each hour)")
hours = [T0 + 3600 * i for i in range(int((NOW - T0) // 3600) + 1)] + [NOW]
base = {}
print("time  " + " | ".join(n[:10] for n in WATCH))
for h in hours:
    r = min(rows, key=lambda x: abs(x["ts"] - h))
    if not base:
        base = dict(r["wallet"])
        if abs(T0 - time.mktime(time.strptime("2026-12-07 00:00", "%Y-%m-%d %H:%M"))) < 60:
            base[ME] = MID_WALLET          # 12-07 only: the recorder had a gap at midnight
    print(hm(r["ts"]) + "  " + " | ".join(f"{r['wallet'].get(n, 0):,}" for n in WATCH))
last = rows[-1]["wallet"]
print("change since 00:00: " + " | ".join(f"{n[:10]} {last.get(n, 0) - base.get(n, 0):+,}" for n in WATCH))
ops = None
for l in reversed(open("logs/react.jsonl", encoding="utf-8").read().splitlines()[-3000:]):
    if '"shop_ops_read"' in l:
        b = re.search(r'\\"balance\\": ([0-9.]+)', l); s = re.search(r'\\"stock_value(?:_at_cost)?\\": ([0-9.]+)', l)
        u = re.search(r'\\"stock_units\\": (\d+)', l)
        if b and s:
            ops = (json.loads(l)["ts"], float(b.group(1)), float(s.group(1)), u and int(u.group(1))); break
if ops:
    print(f"shop_ops_read {hm(ops[0])}: wallet {ops[1]:,.0f} + stock at cost {ops[2]:,.0f} ({ops[3]} units) = {ops[1] + ops[2]:,.0f}")

# 2) sales and buys
sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
sales = [s for s in sales if s["ts"] - SKEW >= T0]
print("\n## 2. sales by hour (count, margin = price - unit_cost - shop_fee)")
byh, bysku = collections.defaultdict(lambda: [0, 0, 0]), collections.defaultdict(lambda: [0, 0, 0])
for s in sales:
    m = s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
    for d, k in ((byh, hr(s["ts"] - SKEW)), (bysku, short.get(s["sku"], s["sku"]))):
        d[k][0] += 1; d[k][1] += s["price"]; d[k][2] += m
for k in sorted(byh):
    print(f"{k}h  {byh[k][0]:3d} sold  revenue {byh[k][1]:9,}  margin {byh[k][2]:9,.0f}")
tot = [sum(v[i] for v in byh.values()) for i in range(3)]
print(f"total {tot[0]} sold, revenue {tot[1]:,}, margin {tot[2]:,.0f}")
print("by product (margin order):")
for k, v in sorted(bysku.items(), key=lambda x: -x[1][2]):
    print(f"  {k:<16} {v[0]:3d} sold  margin {v[2]:8,.0f}")

L = json.load(open(C))
while True:
    page = get(f"/api/ledger?after={L[-1]['seq']}")
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
mine = [e for e in L if e.get("round") == 4 and e["ts"] - SKEW >= T0 and e["data"].get("shop") == ME]
print("\n## 2b. our supply rows (ledger) by hour")
sup = collections.defaultdict(lambda: [0, 0]); supsku = collections.Counter()
for e in mine:
    if e["kind"] == "supply":
        d = e["data"]; sup[hr(e["ts"] - SKEW)][0] += d.get("qty", 1); sup[hr(e["ts"] - SKEW)][1] += d.get("total", 0)
        supsku[short.get(d["sku"], d["sku"])] += d.get("qty", 1)
for k in sorted(sup):
    print(f"{k}h  {sup[k][0]:3d} units  {sup[k][1]:8,}")
print(f"total {sum(v[0] for v in sup.values())} units, {sum(v[1] for v in sup.values()):,}; by product: {dict(supsku.most_common())}")
exp = [e for e in mine if e["kind"] == "expire"]
print("expire rows: " + (", ".join(f"{hm(e['ts'] - SKEW)} {[short.get(s, s) for s in e['data'].get('skus', [])]} cost {e['data'].get('cost')}" for e in exp) or "none"))

# 3) window_buyer v8
def buyer(a, b):
  multi, rq, rb, errs, n429, calls = collections.Counter(), collections.Counter(), collections.Counter(), [], 0, 0
  for l in open("logs/react.jsonl", encoding="utf-8"):
    if '"window_buyer"' not in l:
        continue
    d = json.loads(l)
    if not (a <= d["ts"] < b) or d.get("action") != "window_buyer":
        continue
    calls += 1; o = d.get("observation") or ""
    n429 += o.count("429")
    head, _, tail = o.partition('"declined"')
    got = collections.Counter(re.findall(r'"sku": "(G[0-9a-f]+)", "short"', head))
    for k, v in got.items():
        if v >= 2:
            multi[short.get(k, k)] += 1
    for g in re.findall(r'"sku": "%s", "short": "[^"]*", "grade": "([ABC])"' % RICE, head):
        rb[g] += 1; rq[g] += 1
    for g in re.findall(r'"sku": "%s", "short": "[^"]*", "grade": "([ABC])"' % RICE, tail.split('"errors"')[0]):
        rq[g] += 1
    if '"errors"' in o:
        errs.append(hm(d["ts"]))
  print(f"calls {calls}; calls with 2+ of one product, by product: {dict(multi)}")
  print(f"  rice quotes seen by grade {dict(rq)}; rice bought by grade {dict(rb)}")
  print(f"  calls with errors: {errs or 'none'}; '429' strings: {n429}")


print("\n## 3. window_buyer, tonight and the same hours of the two nights before (v8 live from 00:41 12-07)")
for back in (0, 1, 2):
    print(f"{time.strftime('%m-%d', time.localtime(T0 - back * 86400))}: ", end="")
    buyer(T0 - back * 86400, NOW - back * 86400)
print("rice shelf level (analysis/rice_stock_rate.py), tonight vs the same hours 24 h earlier:")
import subprocess
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
for a, b in ((T0, "now"), (T0 - 86400, fmt(NOW - 86400))):
    out = subprocess.run([sys.executable, "analysis/rice_stock_rate.py", fmt(a), b], capture_output=True, text=True, timeout=200).stdout
    print("  " + "\n  ".join(out.strip().splitlines()[-4:]))

# 4) 소화우유
print("\n## 4. 소화가잘되는우유 since 00:19")
t19 = time.mktime(time.strptime(time.strftime("%Y-%m-%d", time.localtime(T0)) + " 00:19", "%Y-%m-%d %H:%M"))
asks, quoted = set(), set()
for l in open("logs/talk.jsonl", encoding="utf-8"):
    t = json.loads(l)
    if t["ts"] < t19:
        continue
    if re.search(r"소화|락토|유당", t.get("text", "")):
        asks.add(t["from"].split("-")[0])
    if "첨부한 결제서: 소화가잘되는우유" in (t.get("reply") or ""):
        quoted.add(t["from"].split("-")[0])
paid = {(s["ledger_data"].get("buyer") or "").split("-")[0] for s in sales if s["sku"] == LACTO and s["ts"] - SKEW >= t19}
print(f"customers asking (소화/락토/유당) {len(asks)}, quoted {len(quoted)}, paid {len(paid)}; paid and quoted {len(paid & quoted)}")

# 5) incidents
print("\n## 5. night incidents")
kit = open("logs/agent-kit.log", encoding="utf-8", errors="replace").read().splitlines()
day = time.strftime("%Y-%m-%d", time.localtime(T0))
fails = [l for l in kit if "model call failed" in l and l[:10] >= day]
print(f"'model call failed' lines since {day}: {len(fails)}")
try:
    al = [l for l in open("harness/out/alerts.log", encoding="utf-8") if l.strip()]
    print("harness alerts.log (last 8):"); [print("  " + l.rstrip()[:200]) for l in al[-8:]]
except FileNotFoundError:
    print("harness alerts.log: none")

# 6) goals
print("\n## 6. goals")
board = {s["name"]: i + 1 for i, s in enumerate(get("/api/board")["shops"])}
w = last.get(ME, 0); goal_t = time.mktime(time.strptime("2026-12-08 19:00", "%Y-%m-%d %H:%M"))
hl = (goal_t - NOW) / 3600; night = (w - base.get(ME, MID_WALLET)) / max((rows[-1]["ts"] - T0) / 3600, 0.1)
print(f"wallet {w:,} at {hm(rows[-1]['ts'])}; 10M needs {10_000_000 - w:+,} in {hl:.1f} h = {(10_000_000 - w) / hl:,.0f}/h; "
      f"overnight pace {night:,.0f}/h (wallet only)")
print(f"yeonsong2 {last.get('yeonsong2', 0):,}, gap {last.get('yeonsong2', 0) - w:,}; board: "
      + ", ".join(f"{n} {board.get(n)}" for n in WATCH))
