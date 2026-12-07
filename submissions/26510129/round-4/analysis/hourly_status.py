#!/usr/bin/env python3
"""Hourly status for the user's report: board, cash of the watched shops, today's sales, rice stock watch. Read-only.

    python analysis/hourly_status.py

Sources: /api/board (rank), analysis/wallet_watch-1206.jsonl (cash of the six watched shops, server time),
the newest shop_ops_read in logs/react.jsonl (our balance, stock, rice grades, next supply window),
logs/sales.jsonl (market time = server + 395 s), window_buyer observations (rice bought / declined in the last hour).
Rice shelf over the last hour: every ops read whose rice group is whole (complete JSON, or a cut observation where
another sku follows the rice units) counts until the next such read.
Made 12-07 13:5x for the user's "1시간에 한 번씩 이 형태로 쌀 재고 모니터링을 포함해서 보고해줘".
"""
import collections, json, os, re, subprocess, time, urllib.request

RICE, ME, SKEW = "G08f8a849", "jiseokkk", 395
WATCH = ["Kiro Select 가구·가전", "yms979", "yeonsong2", ME, "SUNGJINHO", "정직한 Daintlab마트"]
UA = {"user-agent": "market-study/1.0"}
NOW = time.time()
hm = lambda t: time.strftime("%H:%M", time.localtime(t))
day0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d", time.localtime(NOW)) + " 00:00", "%Y-%m-%d %H:%M"))
H1 = NOW - 3600

print(f"# hourly status {time.strftime('%m-%d %H:%M')}")
try:
    b = json.load(urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai/api/board", headers=UA), timeout=60))["shops"]
    pos = {s["name"]: i + 1 for i, s in enumerate(b)}
    print("board top 6:", ", ".join(f"{i + 1} {s['name']}" for i, s in enumerate(b[:6])), f"| us {pos.get(ME)} | yeonsong2 {pos.get('yeonsong2')}")
except Exception as e:
    print("board: failed", type(e).__name__)

# ops reads (server time)
lines = []
with open("logs/react.jsonl", "rb") as f:
    f.seek(max(0, os.path.getsize("logs/react.jsonl") - 3_000_000))
    lines = f.read().decode("utf-8", "replace").splitlines()[1:]
reads, buys, last_ops = [], [], None
for l in lines:
    if '"shop_ops_read"' not in l and '"window_buyer"' not in l:
        continue
    try:
        d = json.loads(l)
    except ValueError:
        continue
    o = d.get("observation") or ""
    if d.get("action") == "shop_ops_read":
        bal = re.search(r'"balance": ([0-9.]+)', o)
        if bal:
            sv = re.search(r'"stock_value_at_cost": ([0-9.]+)', o); su = re.search(r'"stock_units": (\d+)', o)
            op = re.search(r'"opens_in_seconds": (-?\d+)', o)
            last_ops = (d["ts"], float(bal.group(1)), sv and float(sv.group(1)), su and int(su.group(1)), op and int(op.group(1)))
        ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])"' % RICE, o))
        try:
            st = json.loads(o)["result"]["stock"]
            g = [u.get("grade") for u in st if u.get("sku") == RICE]
        except (ValueError, KeyError, TypeError):
            if not ms or '{"sku": "G' not in o[ms[-1].end():]:
                continue
            g = [m.group(1) for m in ms]
        reads.append((d["ts"], g.count("A"), g.count("B"), g.count("C")))
    elif d.get("action") == "window_buyer" and d["ts"] >= H1:
        head, _, tail = o.partition('"declined"')
        buys.append((d["ts"], re.findall(r'"sku": "%s", "short": "[^"]*", "grade": "([ABC])"' % RICE, head),
                     re.findall(r'"sku": "%s", "short": "[^"]*", "grade": "([ABC])"' % RICE, tail.split('"errors"')[0]),
                     '"errors"' in o))

# wallets
rows = [json.loads(l) for l in open("analysis/wallet_watch-1206.jsonl") if l.strip()]
last = rows[-1]
near = lambda t: min(rows, key=lambda x: abs(x["ts"] - t))["wallet"]
w0, w1 = near(day0), near(H1)
w = dict(last["wallet"])
if last_ops and last_ops[0] > last["ts"]:
    w[ME] = round(last_ops[1])
print(f"\ncash (wallet_watch {hm(last['ts'])}; ours from ops {hm(last_ops[0]) if last_ops else '-'}), since 00:00, last hour:")
for i, n in enumerate(sorted(WATCH, key=lambda n: -w.get(n, 0))):
    print(f"  {i + 1} {n}: {w.get(n, 0):,}  {w.get(n, 0) - w0.get(n, 0):+,}  {w.get(n, 0) - w1.get(n, 0):+,}")
gap = w.get("yeonsong2", 0) - w.get(ME, 0)
gap1 = w1.get("yeonsong2", 0) - w1.get(ME, 0)
print(f"gap to yeonsong2 {gap:,} (an hour ago {gap1:,}, change {gap - gap1:+,})")
goal = time.mktime(time.strptime("2026-12-08 19:00", "%Y-%m-%d %H:%M"))
if NOW < goal:
    hl = (goal - NOW) / 3600; pace = (w[ME] - w0.get(ME, 0)) / max((NOW - day0) / 3600, 0.5)
    print(f"10M: need {10_000_000 - w[ME]:,} in {hl:.1f} h = {(10_000_000 - w[ME]) / hl:,.0f}/h; today's pace {pace:,.0f}/h "
          f"-> {w[ME] + pace * hl:,.0f} at 12-08 19:00 if it holds")
else:
    print(f"10M goal time passed; wallet {w[ME]:,}")
if last_ops:
    print(f"stock {last_ops[3]} units at cost {last_ops[2]:,.0f}; next supply window in {last_ops[4]} s (at {hm(last_ops[0])})")

# sales
S = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
mg = lambda s: s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
td = [s for s in S if s["ts"] - SKEW >= day0]; h1 = [s for s in S if s["ts"] - SKEW >= H1]
try:
    C = os.path.expanduser("~/Desktop/han/agent-market/harness-cache/ledger.json")
    L = json.load(open(C))
    while True:
        page = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", headers=UA), timeout=90))
        L += page
        if len(page) < 500:
            break
    json.dump(L, open(C, "w"), ensure_ascii=False)
    mine = {r["data"]["url"].rstrip("/") for r in L if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("name") == ME}
    st = [r["ts"] - SKEW for r in L if r.get("round") == 4 and r["kind"] == "settle" and (r["data"].get("shop") or "").rstrip("/") in mine]
    print(f"\nledger settles (all our sales, sealed): today {sum(t >= day0 for t in st)}, last hour {sum(t >= H1 for t in st)}")
    # rice sold in the last hour from the ledger: a rice checkout we sent (talk.jsonl) followed by that buyer's settle with us
    orders = {r["data"]["order"]: r["data"].get("buyer") for r in L[-20000:] if r["kind"] == "order"}
    paid = collections.defaultdict(list)
    for r in L[-20000:]:
        d = r["data"]
        if r["kind"] == "settle" and (d.get("shop") or "").rstrip("/") in mine and r["ts"] - SKEW >= H1 - 1200:
            paid[d.get("buyer") or orders.get(d.get("order"))].append(r["ts"] - SKEW)
    Q = re.compile(r"첨부한 결제서: 새청무 쌀 5kg ([ABC])등급 ([\d,]+)크레딧")
    got = []
    for l in open("logs/talk.jsonl", encoding="utf-8").read().splitlines()[-1500:]:
        t = json.loads(l); m = Q.search(t.get("reply") or "")
        if m and t["ts"] >= H1 - 900 and any(t["ts"] - 120 <= x <= t["ts"] + 900 and x >= H1 for x in paid.get(t["from"], [])):
            got.append((t["from"], m.group(1), m.group(2)))
    got = list(dict.fromkeys(got))
    print(f"rice sold last hour (ledger, quote -> settle): {len(got)} " + str(collections.Counter((g, p) for _, g, p in got).most_common()))
except Exception as e:
    print("\nledger: failed", type(e).__name__)
print(f"sales.jsonl (margin; lags the ledger): today {len(td)} (margin {sum(map(mg, td)):,.0f}, rice {sum(1 for s in td if s['sku'] == RICE)}); "
      f"last hour {len(h1)} (margin {sum(map(mg, h1)):,.0f})")
rs = [s for s in h1 if s["sku"] == RICE]
print(f"rice sold last hour: {len(rs)} " + str(collections.Counter((s['ledger_data'].get('grade'), s['price']) for s in rs).most_common()))

# rice watch
print("\nrice watch:")
if reads:
    t, a, bb, c = reads[-1]
    print(f"  now ({hm(t)}): A {a} B {bb} C {c} = {a + bb + c}")
    seg = [r for r in reads if r[0] >= H1 - 600]
    tB0 = tT0 = tB1 = span = 0.0
    for (t0, a0, b0, c0), nxt in zip(seg, seg[1:] + [(NOW, 0, 0, 0)]):
        lo, hi = max(t0, H1), nxt[0]
        if hi <= lo:
            continue
        dt = hi - lo; span += dt
        tB0 += dt * (b0 == 0); tB1 += dt * (b0 == 1); tT0 += dt * (a0 + b0 + c0 == 0)
    if span:
        print(f"  last hour: B 0 for {tB0 / 60:.0f} min, B 1 for {tB1 / 60:.0f} min, all rice 0 for {tT0 / 60:.0f} min (of {span / 60:.0f} min seen)")
    lows = [r for r in reads if r[0] >= H1]
    if lows:
        print(f"  last hour min C {min(r[3] for r in lows)}, min total {min(r[1] + r[2] + r[3] for r in lows)}")
print("  buyer last hour: " + ("; ".join(f"{hm(t)} bought {b or '-'} declined {d or '-'}{' ERR' if e else ''}" for t, b, d, e in buys) or "no window_buyer call"))
p = subprocess.run(["pgrep", "-af", "rice_c_floor_watch.py"], capture_output=True, text=True).stdout.strip()
print("  C floor watcher: " + (p.split("rice_c_floor_watch.py")[-1].strip() + " mode running" if p else "NOT running"))
plan = json.load(open("plan.json")).get(RICE, {})
print(f"  plan: buy {plan.get('buy')} target {plan.get('target')} price {plan.get('price')} min_hours {plan.get('min_hours')}")
