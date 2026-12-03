#!/usr/bin/env python3
"""24-hour test of the regulars' 3% (shop_handler v20, live 12-03 00:26:42 KST, owner message 49). Read-only.

    python analysis/regular_discount_24h.py <cache dir with ledger.json>

Compares three 24-hour windows, each starting at 00:26:42 KST: 12-01 (v19), 12-02 (v19), 12-03 (v20).
Full 24-hour windows hold time of day equal; day-to-day demand is not held equal, so the market's own settle
count in each window is printed as the control and our share of it is the fairer number.

Sources: logs/sales.jsonl (ts = market clock, 395 s ahead of the server), logs/talk.jsonl (ts = server clock),
plan.json (prices; unchanged from 12-02 00:26 to now, egg prices changed 12-01 16:48 and 17:02 inside the first
window), the public ledger (market-wide settles), Maroo RPC and /api/board.

Definitions
  regular       the buyer appears in an earlier sale of ours (what v20 checks: the buyer in logs/sales.jsonl)
  price class   'full' = plan price of the grade, 'reg3' = int(full*.97)//10*10, 'other' = anything else
  checkout      a reply to a customer that says "첨부한 결제서"; paid = a sale to that customer within 7 min of it
  told          a reply that says "다음 구매부터 단골 3%" (v20's line to a first-time customer)
  came back     a first-time buyer whose first purchase falls in the window's first 12 h and who bought again within
                12 h of that first purchase (the same rule for all windows, so the shorter follow-up of the
                last window does not count against it)
"""
import collections
import json
import os
import sys
import time
import urllib.request

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
WALLET = "0x34D08Fb0400aBE3aAE8D425AE3d1acAC8022306D"
R4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
C = sys.argv[1].rstrip("/")
T_V20 = time.mktime(time.strptime("2026-12-03 00:26:42", "%Y-%m-%d %H:%M:%S"))   # server clock (KST)
WINDOWS = [("12-01 (v19)", T_V20 - 2 * 86400), ("12-02 (v19)", T_V20 - 86400), ("12-03 (v20)", T_V20)]
ITEMS = ["새청무 쌀 5kg", "계란 20구", "그릭요거트 400g×2", "흰우유 200mL×24", "삼겹살 500g"]


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))


def jl(path):
    out = []
    for x in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def balance(addr):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16) / 1e15


# ---------- ledger: bring the cache up to now and save it
L = json.load(open(C + "/ledger.json", encoding="utf-8"))
after = L[-1]["seq"]
while True:
    page = get(f"/api/ledger?after={after}")
    L += page
    if len(page) < 500:
        break
    after = page[-1]["seq"]
json.dump(L, open(C + "/ledger.json", "w", encoding="utf-8"), ensure_ascii=False)
L = [e for e in L if e.get("round") == 4]
market_settles = [e["ts"] - SKEW for e in L if e["kind"] == "settle"]

plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
sales = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s.get("buyer") or s.get("ledger_data", {}).get("buyer")
    s["grade"] = s.get("grade") or s.get("ledger_data", {}).get("grade")
    s["short"] = plan.get(s["sku"], {}).get("short", s.get("name", s["sku"])[:16])
talk = [r for r in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(r.get("from"))]

first_buy = {}
for s in sales:
    first_buy.setdefault(s["buyer"], s["t"])


def price_class(s):
    full = plan.get(s["sku"], {}).get("price", {}).get(s["grade"])
    if full is None:
        return "other", 0
    if s["price"] == full:
        return "full", 0
    if s["price"] == int(full * .97) // 10 * 10:
        return "reg3", full - s["price"]
    return "other", 0


rows = []
for label, t0 in WINDOWS:
    t1 = t0 + 86400
    W = [s for s in sales if t0 <= s["t"] < t1]
    if not W:
        continue
    r = {"label": label, "partial_h": (min(t1, time.time()) - t0) / 3600}
    r["sales"] = len(W)
    r["revenue"] = sum(s["price"] for s in W)
    r["cash_left"] = sum(s["cash_left"] for s in W)
    r["market"] = sum(t0 <= t < t1 for t in market_settles)
    r["share"] = 100 * r["sales"] / r["market"] if r["market"] else 0
    r["neg"] = [s for s in W if s["cash_left"] < 0]
    # regulars
    reg = [s for s in W if first_buy[s["buyer"]] < s["t"]]
    same = [s for s in W if any(o["buyer"] == s["buyer"] and o["sku"] == s["sku"] and o["t"] < s["t"] for o in sales)]
    r["reg_sales"], r["same_sku"] = len(reg), len(same)
    r["buyers"] = len({s["buyer"] for s in W})
    r["new_buyers"] = len({s["buyer"] for s in W if t0 <= first_buy[s["buyer"]] < t1})
    # price classes and the discount given
    cls = collections.Counter()
    disc = 0
    for s in W:
        c, d = price_class(s)
        cls[c] += 1
        disc += d
    r["cls"], r["disc"] = cls, disc
    # checkouts paid within 7 minutes
    visits = [x for x in talk if t0 <= x["ts"] < t1]
    co = [x for x in visits if "첨부한 결제서" in str(x.get("reply"))]
    paid = [x for x in co if any(s["buyer"] == x["from"] and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales)]
    co_reg = [x for x in co if first_buy.get(x["from"], 9e18) < x["ts"]]
    paid_reg = [x for x in co_reg if x in paid]
    r["visits"], r["co"], r["paid"] = len(visits), len(co), len(paid)
    r["co_new"], r["paid_new"] = len(co) - len(co_reg), len(paid) - len(paid_reg)
    r["co_reg"], r["paid_reg"] = len(co_reg), len(paid_reg)
    # first-time buyers of the first 12 h who bought again within 12 h
    fresh = [b for b, t in first_buy.items() if t0 <= t < t0 + 43200]
    back = [b for b in fresh if any(s["buyer"] == b and first_buy[b] < s["t"] <= first_buy[b] + 43200 for s in sales)]
    r["fresh"], r["back"] = len(fresh), len(back)
    # v20's "다음 구매부터" line
    told = {}
    for x in visits:
        if "다음 구매부터 단골 3%" in str(x.get("reply")):
            told.setdefault(x["from"], x["ts"])
    told_bought = [b for b, t in told.items() if any(s["buyer"] == b and s["t"] >= t - 30 for s in sales)]
    told_again = [b for b in told_bought if sum(s["buyer"] == b and s["t"] >= told[b] - 30 for s in sales) >= 2]
    r["told"], r["told_bought"], r["told_again"] = len(told), len(told_bought), len(told_again)
    # the regulars' pool grows every day: purchases a day per customer who had bought before the window opened
    pool = {b for b, t in first_buy.items() if t < t0}
    r["pool"], r["pool_buys"] = len(pool), sum(s["buyer"] in pool for s in W)
    r["pool_buyers"] = len({s["buyer"] for s in W if s["buyer"] in pool})
    # rice checkouts paid within 7 min, split by regular / first-time
    rc = [x for x in co if "첨부한 결제서: 새청무" in str(x.get("reply"))]
    rp = [x for x in rc if any(s["buyer"] == x["from"] and s["sku"] == "G08f8a849" and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales)]
    rreg = [x for x in rc if first_buy.get(x["from"], 9e18) < x["ts"]]
    r["rice"] = (len(rp), len(rc), len([x for x in rp if x in rreg]), len(rreg))
    r["items"] = collections.Counter(s["short"] for s in W)
    r["item_cash"] = collections.defaultdict(float)
    for s in W:
        r["item_cash"][s["short"]] += s["cash_left"]
    rows.append(r)

pc = lambda a, b: f"{100 * a / b:.0f}%" if b else "-"
print(f"windows of 24 h from 00:26:42 KST; now {time.strftime('%m-%d %H:%M')}; ledger to "
      f"{time.strftime('%m-%d %H:%M', time.localtime(L[-1]['ts'] - SKEW))}\n")
print("| | " + " | ".join(r["label"] + (f" ({r['partial_h']:.1f} h)" if r["partial_h"] < 23.9 else "") for r in rows) + " |")
print("|---|" + "---:|" * len(rows))
line = lambda name, f: print(f"| {name} | " + " | ".join(f(r) for r in rows) + " |")
line("sales", lambda r: str(r["sales"]))
line("market settles (all shops)", lambda r: f"{r['market']:,}")
line("our share of the market", lambda r: f"{r['share']:.2f}%")
line("revenue", lambda r: f"{r['revenue']:,}")
line("cash left (sum)", lambda r: f"{r['cash_left']:,.0f}")
line("cash left a sale", lambda r: f"{r['cash_left'] / r['sales']:,.0f}")
line("sales below cost", lambda r: f"{len(r['neg'])} ({sum(s['cash_left'] for s in r['neg']):,.0f})")
line("different buyers / new buyers", lambda r: f"{r['buyers']} / {r['new_buyers']}")
line("sales to regulars (bought from us before)", lambda r: f"{r['reg_sales']} ({pc(r['reg_sales'], r['sales'])})")
line("same product bought from us before", lambda r: f"{r['same_sku']} ({pc(r['same_sku'], r['sales'])})")
line("price: full / reg 3% / other", lambda r: f"{r['cls']['full']} / {r['cls']['reg3']} / {r['cls']['other']}")
line("discount given (plan price - price)", lambda r: f"{r['disc']:,}")
line("customer messages", lambda r: str(r["visits"]))
line("checkouts paid in 7 min, all", lambda r: f"{r['paid']}/{r['co']} ({pc(r['paid'], r['co'])})")
line("  first-time customers", lambda r: f"{r['paid_new']}/{r['co_new']} ({pc(r['paid_new'], r['co_new'])})")
line("  regulars", lambda r: f"{r['paid_reg']}/{r['co_reg']} ({pc(r['paid_reg'], r['co_reg'])})")
line("new buyers of the first 12 h back within 12 h", lambda r: f"{r['back']}/{r['fresh']} ({pc(r['back'], r['fresh'])})")
line("told '다음 구매부터 3%' / bought / bought again", lambda r: f"{r['told']} / {r['told_bought']} / {r['told_again']}" if r["told"] else "-")
line("customers who had bought before the window", lambda r: str(r["pool"]))
line("  of them bought in the window", lambda r: f"{r['pool_buyers']} ({pc(r['pool_buyers'], r['pool'])})")
line("  their purchases a customer a day", lambda r: f"{r['pool_buys'] / r['pool']:.2f}" if r["pool"] else "-")
line("rice checkouts paid in 7 min, all", lambda r: f"{r['rice'][0]}/{r['rice'][1]} ({pc(r['rice'][0], r['rice'][1])})")
line("  regulars", lambda r: f"{r['rice'][2]}/{r['rice'][3]} ({pc(r['rice'][2], r['rice'][3])})")
line("  first-time", lambda r: f"{r['rice'][0] - r['rice'][2]}/{r['rice'][1] - r['rice'][3]} ({pc(r['rice'][0] - r['rice'][2], r['rice'][1] - r['rice'][3])})")
print()
print("| product, sales (cash left) | " + " | ".join(r["label"] for r in rows) + " |")
print("|---|" + "---:|" * len(rows))
names = [n for n in ITEMS] + sorted({n for r in rows for n in r["items"]} - set(ITEMS), key=lambda n: -sum(r["items"][n] for r in rows))
for n in names:
    line(n, lambda r, n=n: f"{r['items'][n]} ({r['item_cash'][n]:,.0f})")

last = rows[-1]
if last["neg"]:
    print("\nsales below cost in the v20 window:")
    for s in last["neg"]:
        c, d = price_class(s)
        print(f"- {time.strftime('%m-%d %H:%M', time.localtime(s['t']))} {s['short']} {s['grade']} price {s['price']:,} ({c}) "
              f"unit cost {s['unit_cost']:,.0f} cash left {s['cash_left']:,.0f} buyer {s['buyer']}")

board = get("/api/board")
me = next((s for s in board["shops"] if s["name"] == "jiseokkk"), {})
w = balance(WALLET)
print(f"\nwallet now {w:,.0f} ({w - 5e6:+,.0f} from the 5,000,000 start); board rank {me.get('rank')} of {len(board['shops'])}")
