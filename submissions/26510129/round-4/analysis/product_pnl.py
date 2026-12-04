#!/usr/bin/env python3
"""Which of our products lose money? Per product profit and loss over the last H hours, then each product against the
market. Read-only.

    python analysis/product_pnl.py <cache dir with ledger.json> [hours=72]

Per SKU, from our own logs and the public ledger:
  sold, revenue, "left" = price - unit cost - shop fee summed over sales (logs/sales.jsonl cash_left),
  sales below cost (left < 0) and their loss,
  expired = our units that expired in the window (ledger "expire" rows), at cost,
  refunds = refunds.json payments in the window (deduplicated by order and tx),
  net = left - expired - refunds, and net per unit sold,
  checkouts quoted to customers and the share paid within 7 min (logs/talk.jsonl),
  stock now at cost (latest shop_ops_read observation in logs/react.jsonl).
Market, last 24 h: open settles of other shops for the SKU, their median price by grade, against our plan price.
"""
import collections, json, re, statistics as st, sys, time, urllib.request

MARKET = "https://market.ourolabs.ai"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
H = float(sys.argv[2]) if len(sys.argv) > 2 else 72
NOW = time.time()
T0 = NOW - H * 3600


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
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda d: url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))

plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
short2sku = {v["short"]: k for k, v in plan.items()}
sales = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s["ledger_data"].get("buyer")
    s["grade"] = s["ledger_data"].get("grade")
order2sku = {s["order"]: s["sku"] for s in sales}
names = {s["sku"]: s["name"] for s in sales}
W = [s for s in sales if s["t"] >= T0]

row = collections.defaultdict(lambda: collections.Counter())
grades = collections.defaultdict(collections.Counter)
for s in W:
    r = row[s["sku"]]
    r["sold"] += 1
    r["revenue"] += s["price"]
    r["left"] += s["cash_left"]
    grades[s["sku"]][s["grade"]] += 1
    if s["cash_left"] < 0:
        r["below"] += 1
        r["below_loss"] += s["cash_left"]
for e in L:
    d = e["data"]
    if e["ts"] - SKEW < T0:
        continue
    if e["kind"] == "expire" and d.get("shop") == "jiseokkk":
        skus = d.get("skus") or []
        for sku in skus:
            row[sku]["expired"] += 1
            row[sku]["expired_cost"] += d.get("cost", 0) / max(1, len(skus))
    if e["kind"] == "supply" and d.get("shop") == "jiseokkk":
        row[d["sku"]]["bought"] += d.get("qty", 0)
        row[d["sku"]]["bought_cost"] += d.get("total", 0)
seen = set()
for x in json.load(open(R4 + "/refunds.json", encoding="utf-8")):
    k = (x.get("order"), x.get("tx"))
    if k in seen or x.get("at", 0) < T0:
        continue
    seen.add(k)
    sku = order2sku.get(x.get("order"), "?")
    row[sku]["refunds"] += 1
    row[sku]["refund_amt"] += x.get("amount", 0)

talk = [r for r in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(r.get("from")) and r["ts"] >= T0]
for x in talk:
    m = re.search(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧", str(x.get("reply")))
    if not m:
        continue
    n = m.group(1).strip()
    sku = short2sku.get(n) or next((k for s, k in short2sku.items() if n.startswith(s) or s.startswith(n)), None)
    if not sku:
        continue
    row[sku]["quoted"] += 1
    row[sku]["paid7"] += any(s["buyer"] == x["from"] and s["sku"] == sku and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales)

stock = collections.defaultdict(lambda: [0, 0, []])
for line in reversed(open(R4 + "/logs/react.jsonl", encoding="utf-8").readlines()):
    r = json.loads(line)
    if r.get("action") == "shop_ops_read" and "stock_units" in str(r.get("observation")):
        for u in json.loads(r["observation"])["result"]["stock"]:
            v = stock[u["sku"]]
            v[0] += 1
            v[1] += u["cost"]
            v[2].append(u["grade"])
        break

# market, last 24 h, other shops' open settles
mk = collections.defaultdict(lambda: collections.defaultdict(list))
mk_units = collections.Counter()
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku") and e["ts"] - SKEW >= NOW - 86400 and shop_of(d) != "jiseokkk":
        mk[d["sku"]][d.get("grade") or "?"].append(d["amount"])
        mk_units[d["sku"]] += 1
our24 = collections.Counter(s["sku"] for s in sales if s["t"] >= NOW - 86400)

label = lambda sku: plan.get(sku, {}).get("short") or names.get(sku, sku)[:18]
print(f"window: last {H:.0f} h ({time.strftime('%m-%d %H:%M', time.localtime(T0))} -> {time.strftime('%m-%d %H:%M', time.localtime(NOW))} server time)\n")
print("| product | target | sold | grades sold | left | below cost | expired (cost) | refunds | net | net/unit | quoted -> paid 7 min | stock now (cost) |")
print("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|")
tot = collections.Counter()
for sku in sorted(row, key=lambda k: -(row[k]["left"] - row[k]["expired_cost"] - row[k]["refund_amt"])):
    r = row[sku]
    net = r["left"] - r["expired_cost"] - r["refund_amt"]
    for k in ("sold", "revenue", "left", "expired_cost", "refund_amt"):
        tot[k] += r[k]
    tot["net"] += net
    g = " ".join(f"{k}{v}" for k, v in sorted(grades[sku].items()))
    sv = stock.get(sku)
    print(f"| {label(sku)} | {plan.get(sku, {}).get('target', '-')} | {r['sold']} | {g} | {r['left']:,.0f} | "
          f"{r['below']} ({r['below_loss']:,.0f}) | {r['expired']} ({r['expired_cost']:,.0f}) | {r['refunds']} ({r['refund_amt']:,}) | "
          f"**{net:,.0f}** | {net / r['sold']:,.0f} | {r['quoted']} -> {r['paid7']} | "
          f"{(str(sv[0]) + ' ' + ''.join(sv[2]) + ' (' + format(sv[1], ',') + ')') if sv else '-'} |" if r["sold"] else
          f"| {label(sku)} | {plan.get(sku, {}).get('target', '-')} | 0 | - | 0 | - | {r['expired']} ({r['expired_cost']:,.0f}) | "
          f"{r['refunds']} ({r['refund_amt']:,}) | **{net:,.0f}** | - | {r['quoted']} -> {r['paid7']} | "
          f"{(str(sv[0]) + ' ' + ''.join(sv[2]) + ' (' + format(sv[1], ',') + ')') if sv else '-'} |")
print(f"\ntotal: {tot['sold']} sold, revenue {tot['revenue']:,}, left {tot['left']:,.0f}, expired {tot['expired_cost']:,.0f}, "
      f"refunds {tot['refund_amt']:,}, net {tot['net']:,.0f} ({tot['net'] / (H / 24):,.0f} a day)")

print("\n## our plan products against the market, last 24 h (other shops' open settles; ours from sales.jsonl)")
print("| product | our price A/B/C | market median A / B / C (n) | market units | our units | our share |")
print("|---|---|---|---:|---:|---:|")
for sku, p in plan.items():
    if not p.get("target") and not our24[sku]:
        continue
    pr = p["price"]
    med = " / ".join(f"{st.median(mk[sku][g]):,.0f} ({len(mk[sku][g])})" if mk[sku].get(g) else "-" for g in "ABC")
    m, o = mk_units[sku], our24[sku]
    print(f"| {p['short']} | {pr.get('A', 0):,}/{pr.get('B', 0):,}/{pr.get('C', 0):,} | {med} | {m} | {o} | "
          f"{100 * o / (m + o):.0f}% |" if m + o else f"| {p['short']} | - | {med} | 0 | 0 | - |")
