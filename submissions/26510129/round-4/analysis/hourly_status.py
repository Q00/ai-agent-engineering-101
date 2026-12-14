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
    hl = (goal - NOW) / 3600
    if NOW - day0 >= 6 * 3600:
        pace, pl = (w[ME] - w0.get(ME, 0)) / ((NOW - day0) / 3600), "today's pace"
    else:                                    # too early in the day: use the last 12 h
        w12 = near(NOW - 12 * 3600); pace, pl = (w[ME] - w12.get(ME, 0)) / 12, "last-12-h pace"
    print(f"10M: need {10_000_000 - w[ME]:,} in {hl:.1f} h = {(10_000_000 - w[ME]) / hl:,.0f}/h; {pl} {pace:,.0f}/h "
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
# 12-12 22:5x: the rule moved to the system crontab (harness/owner_cron.py cfloor every 5 min), which runs without a session
cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
if "owner_cron.py cfloor" in cron:
    olog = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "out", "owner_cron.log")
    last = open(olog, encoding="utf-8").read().strip().splitlines()[-1:] if os.path.exists(olog) else []
    print("  C floor rule: system crontab every 5 min (owner_cron.py)" + (f"; last log: {last[0][:150]}" if last else "; no message sent yet"))
plan = json.load(open("plan.json")).get(RICE, {})
print(f"  plan: buy {plan.get('buy')} target {plan.get('target')} price {plan.get('price')} min_hours {plan.get('min_hours')}")

# milk watch: owner messages 75-76 (12-07 16:22): name "흰우유 200mL 개별포장×24" + shop_handler v27's per-pack line for
# small-pack askers. Same split and "paid" rule as analysis/milk_small_pack_check.py (baseline there: 48 h before).
print("\nmilk watch (since 12-07 16:22; baseline 48 h before: 흰우유 small-pack askers 8/38 paid = 21%, others 39/51 = 76%, 22.0 sold a day; 소화우유 others 19/23 = 83%, 10.5 a day):")
try:
    TM = time.mktime(time.strptime("2026-12-07 16:22", "%Y-%m-%d %H:%M"))
    WHITE, LACTO, LINE = "Ge0830546", "G0011e806", "낱개로는 팔지 않습니다"
    SMALL = re.compile("낱개|소량|소포장|소용량|작은|한 ?팩|1~2팩|한두|혼자|너무 많|많아서|많으면")
    blank = lambda s: re.sub(r"([가-힣A-Za-z0-9]+) *(?:말고|아니고|아니라|빼고)", lambda m: " " * len(m.group()), s)
    QM = re.compile(r"첨부한 결제서: (흰우유[^\n]*?|소화가잘되는우유[^\n]*?) ([ABC])등급 ([\d,]+)크레딧")
    rows4 = [r for r in L if r["ts"] - 457 >= TM - 120]
    mord = {r["data"]["order"]: r["data"].get("buyer") for r in rows4 if r["kind"] == "order"}
    mpaid = collections.defaultdict(list)
    for r in rows4:
        d = r["data"]
        if r["kind"] == "settle" and (d.get("shop") or "").rstrip("/") in mine:
            mpaid[d.get("buyer") or mord.get(d.get("order"))].append(r["ts"] - 457)
    mt = [t for t in (json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip())
          if t["ts"] >= TM and "owner-test" not in str(t.get("from"))]
    bycust = collections.defaultdict(list)
    for t in mt:
        bycust[t["from"]].append(t)
    seen = {}
    for t in mt:
        m = QM.search(t.get("reply") or "")
        if m:
            seen.setdefault((t["from"], int(t["ts"] // 3600)), (t, "흰우유" if m.group(1).startswith("흰우유") else "소화우유"))
    hrs = max((NOW - TM) / 3600, 0.1)
    pays = lambda t: any(t["ts"] - 120 <= x <= t["ts"] + 1200 for x in mpaid.get(t["from"], []))
    for prod in ("흰우유", "소화우유"):
        out = []
        for small in (True, False):
            rs = [t for (t, p) in seen.values() if p == prod and bool(SMALL.search(blank(t.get("text", "")))) == small]
            old = [t for t in rs if t["ts"] < NOW - 300]
            p = sum(1 for t in old if pays(t))
            out.append(f"{'small-pack askers' if small else 'others'} quoted {len(rs)} (judged {len(old)}, paid {p}{f' = {p / len(old):.0%}' if old else ''})")
        sold = sum(1 for (t, p) in seen.values() if p == prod and pays(t))
        print(f"  {prod}: " + "; ".join(out) + f"; paid checkouts {sold} in {hrs:.1f} h = {sold / hrs * 24:.1f}/day")
    got = [t for t in mt if LINE in (t.get("reply") or "")]
    disp = sum(1 for t in got for x in bycust[t["from"]] if t["ts"] < x["ts"] <= t["ts"] + 1200
               and re.search(r"금액이 다|가격이 다|454|554|642|746", x.get("text", "")))
    lh = sum(1 for (t, _) in seen.values() if t["ts"] >= H1)
    print(f"  replies with the new line {len(got)} (those customers paid: {sum(1 for t in got if pays(t))}); amount disputes after it {disp}; "
          f"tool-error replies since the change {sum('확인할 수 없습니다' in (t.get('reply') or '') for t in mt)}; milk checkouts in the last hour {lh}")
    for t in got[-3:]:
        nxt = [x.get("text", "") for x in bycust[t["from"]] if t["ts"] < x["ts"] <= t["ts"] + 1200]
        print(f"    {hm(t['ts'])} {'PAID' if pays(t) else 'unpaid'} {str(t['from'])[:10]}: " + (nxt[0][:100].replace(chr(10), ' ') if nxt else (t.get('text') or '')[:100].replace(chr(10), ' ')))
    shops = json.load(urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai/api/shops", headers=UA), timeout=30))["shops"]
    stk = next(s for s in shops if s["name"] == ME)["stock"]
    pl = json.load(open("plan.json"))
    print(f"  stock now: 흰우유 {stk.get(WHITE, 0)}, 소화우유 {stk.get(LACTO, 0)}; plan name '{pl[WHITE].get('short')}', price {pl[WHITE].get('price')}; "
          f"shop_handler version {json.load(open('tools/shop_handler/forge.json')).get('version')}")
except Exception as e:
    print("  milk watch failed:", type(e).__name__, e)

# market pulse (12-08 00:4x, user: "새벽 시장 동태가 중요해"): the last hour against the same clock hour on the two
# nights before, from the public ledger (ledger time = server + 457 s): all settles, ours and our share, open rice
# sales by shop and price, rice supply units (market vs ours).
print("\nmarket pulse (last hour vs the same hour 1 and 2 days before):")
try:
    u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("role") == "shop"}
    shopname = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
    RICE_ = "G08f8a849"
    for back in (0, 1, 2):
        a, b = H1 - back * 86400, NOW - back * 86400
        win = [r for r in L if r.get("round") == 4 and a <= r["ts"] - 457 < b]
        st_ = [r for r in win if r["kind"] == "settle"]
        ours = sum(1 for r in st_ if shopname(r["data"]) == ME)
        rice = [r for r in st_ if r["data"].get("item") == RICE_]
        sup = [r for r in win if r["kind"] == "supply" and r["data"].get("sku") == RICE_]
        sup_us = sum(max(1, r["data"].get("qty", 1)) for r in sup if shopname(r["data"]) == ME)
        line = (f"  {'now' if back == 0 else f'-{back}d'} {time.strftime('%m-%d %H:%M', time.localtime(a))}: market settles {len(st_)}, ours {ours} "
                f"({ours / max(len(st_), 1):.0%}); open rice sales {len(rice)}; rice supply units {sum(max(1, r['data'].get('qty', 1)) for r in sup)} (ours {sup_us})")
        print(line)
        if back == 0:
            by = collections.defaultdict(list)
            for r in rice:
                by[shopname(r["data"])].append((r["data"].get("grade"), r["data"].get("amount")))
            print("    open rice by shop: " + ("; ".join(f"{s} {len(v)} ({', '.join(f'{g} {a:,}' for g, a in v[:3])})" for s, v in sorted(by.items(), key=lambda x: -len(x[1]))[:6]) or "none"))
except Exception as e:
    print("  market pulse failed:", type(e).__name__, e)
