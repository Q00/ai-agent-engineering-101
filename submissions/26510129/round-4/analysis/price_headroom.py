#!/usr/bin/env python3
"""Can some products carry a higher price? Read-only.

    python analysis/price_headroom.py <cache dir with ledger.json> [hours=72]

Per product, from our checkouts in logs/talk.jsonl (the "첨부한 결제서: <name> <grade>등급 <price>크레딧" line):
  quotes -> paid within 7 min (logs/sales.jsonl, same buyer and SKU),
  quotes and paid split by quoted price: since 12-05 08:30 regulars get 3% off, so each product has two prices,
  regulars' and first-timers' (loyalty is mixed into that split, so read it as a hint, not a test),
  unpaid customers who bought the same SKU at another shop within 30 min (open ledger settles), and at what price,
  unpaid customers who mention price (비싸, 더 싸, 다른 가게, 깎 ...) within 15 min.
Made 12-05 19:30.
"""
import collections, json, re, statistics as st, sys, time

SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
H = float(sys.argv[2]) if len(sys.argv) > 2 else 72
NOW = time.time()
T0 = NOW - H * 3600
L = [e for e in json.load(open(C + "/ledger.json", encoding="utf-8")) if e.get("round") == 4]
u2n = {e["data"]["url"].rstrip("/"): e["data"]["name"] for e in L
       if e["kind"] == "join" and e["data"].get("role") == "shop" and e["data"].get("url")}
sh = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
other = collections.defaultdict(list)
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku") and d.get("buyer") and sh(d) != "jiseokkk":
        other[d["buyer"]].append((e["ts"] - SKEW, d["sku"], d.get("amount"), sh(d)))
plan = json.load(open(R4 + "/plan.json", encoding="utf-8"))
short2sku = {v["short"]: k for k, v in plan.items() if isinstance(v, dict) and "short" in v}


def jl(p):
    out = []
    for x in open(p, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


sales = jl(R4 + "/logs/sales.jsonl")
for s in sales:
    s["t"] = s["ts"] - SKEW
talk = [x for x in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(x.get("from")) and x["ts"] >= T0]
PRICE = re.compile(r"비싸|비싼|가격이 높|더 싸|싼 곳|저렴한 곳|다른 가게|가격 차이|깎|할인해")
R = collections.defaultdict(lambda: {"q": 0, "paid": 0, "lost": [], "complain": 0,
                                     "qp": collections.Counter(), "pp": collections.Counter()})
for i, x in enumerate(talk):
    m = re.search(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧", str(x.get("reply")))
    if not m:
        continue
    nm = m.group(1).strip()
    sku = short2sku.get(nm) or next((k for s_, k in short2sku.items() if nm.startswith(s_) or s_.startswith(nm)), None)
    if not sku:
        continue
    g, price, r = m.group(2), int(m.group(3).replace(",", "")), R[nm]
    r["q"] += 1
    r["qp"][(g, price)] += 1
    if any(s["ledger_data"].get("buyer") == x["from"] and s["sku"] == sku and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales):
        r["paid"] += 1
        r["pp"][(g, price)] += 1
        continue
    alt = [o for o in other.get(x["from"], []) if o[1] == sku and x["ts"] - 60 <= o[0] <= x["ts"] + 1800]
    if alt:
        r["lost"].append((price, alt[0][2], alt[0][3]))
    if any(PRICE.search(str(y.get("text"))) for y in talk[i + 1:i + 40] if y["from"] == x["from"] and y["ts"] <= x["ts"] + 900):
        r["complain"] += 1
print(f"last {H:.0f} h: quotes -> paid in 7 min | unpaid who bought the same SKU elsewhere within 30 min | price complaints")
for nm, r in sorted(R.items(), key=lambda kv: -kv[1]["q"]):
    lp = [b for a, b, c in r["lost"] if b]
    print(f"- {nm}: {r['q']} -> {r['paid']} ({100 * r['paid'] / max(1, r['q']):.0f}%) | lost to others {len(r['lost'])}"
          + (f" (their median {st.median(lp):,.0f}; {collections.Counter(c for a, b, c in r['lost']).most_common(3)})" if lp else "")
          + f" | price complaints {r['complain']}")
    print("     paid/quoted by price: " + ", ".join(f"{g}{p:,}: {r['pp'][(g, p)]}/{n}" for (g, p), n in
                                                   sorted(r["qp"].items(), key=lambda kv: -kv[1])[:6]))
