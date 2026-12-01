#!/usr/bin/env python3
"""How much fresh stock do other shops hold, how fast does it turn, how much expires? Read-only, from the public ledger.

    python analysis/fresh_cap.py <cache folder>   (ledger.json, ledger-tail-now.json, catalog.json; the tail is refreshed)
"""
import collections, json, statistics as st, sys, time, urllib.request
C = sys.argv[1].rstrip("/"); SKEW = 395; ME = "jiseokkk"
UA = {"user-agent": "market-study/1.0"}
def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai" + p, headers=UA), timeout=90))
old = json.load(open(C + "/ledger.json")); tail = json.load(open(C + "/ledger-tail-now.json")); after = (tail or old)[-1]["seq"]
while True:
    page = get(f"/api/ledger?after={after}"); tail += page
    if len(page) < 500: break
    after = page[-1]["seq"]
json.dump(tail, open(C + "/ledger-tail-now.json", "w"), ensure_ascii=False)
L = [e for e in old + tail if e.get("round") == 4]
cat = {c["sku"]: c for c in json.load(open(C + "/catalog.json"))}
fresh = lambda sku: (cat.get(sku) or {}).get("kind") == "food" and 0 < float((cat.get(sku) or {}).get("shelf_hours") or 0) <= 168
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"): url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda u: url2name.get((u or "").rstrip("/"), "?")
t1 = L[-1]["ts"]; H = 48 * 3600
U = {}                                     # unit -> [shop, sku, cost, t_buy, t_out, how, price, fee]
sealed = collections.Counter()
for e in L:
    d = e["data"]; k = e["kind"]
    if k == "supply" and d.get("qty"):
        for u in d.get("units") or []:
            if isinstance(u, str): U[u] = [d["shop"], d["sku"], (d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)) / d["qty"], e["ts"], None, None, 0, 0]
    elif k == "settle":
        if d.get("sealed"): sealed[shop_of(d["shop"])] += 1
        elif d.get("unit") in U:
            x = U[d["unit"]]; x[4], x[5], x[6], x[7] = e["ts"], "sold", d["amount"], d.get("shop_fee") or 0
    elif k == "expire":
        for u in d.get("units") or []:
            if u in U and U[u][4] is None: U[u][4], U[u][5] = e["ts"], "expired"
print(f"ledger through {time.strftime('%m-%d %H:%M', time.localtime(t1 - SKEW))}")
by = collections.defaultdict(list)
for u, x in U.items(): by[x[0]].append(x)
def level(units, t, f):
    return sum(x[2] for x in units if f(x[1]) and x[3] <= t and (x[4] is None or x[4] > t))
print("\nfresh food (shelf life up to 168 h), last 48 h, shops without sealed sales")
print("shop | fresh stock at cost: now, average, highest (hourly) | fresh units bought, sold, expired | expired cost / bought cost | hours on shelf before sale: median, 90% | left on fresh sales after fee, cost and expiry | all other stock now")
rows = []
for n, units in by.items():
    if sealed[n] > 5: continue
    fu = [x for x in units if fresh(x[1])]
    bought = [x for x in fu if x[3] > t1 - H]
    if len(bought) < 15 and n != ME: continue
    sold = [x for x in fu if x[5] == "sold" and x[4] > t1 - H]
    exp = [x for x in fu if x[5] == "expired" and x[4] > t1 - H]
    lv = [level(units, t1 - h * 3600, fresh) for h in range(0, 48)]
    hrs = sorted((x[4] - x[3]) / 3600 for x in sold)
    profit = sum(x[6] - x[7] - x[2] for x in sold) - sum(x[2] for x in exp) - 205 * len(bought)
    rows.append((sum(x[6] for x in sold), n, lv[0], st.mean(lv), max(lv), len(bought), len(sold), len(exp), sum(x[2] for x in exp) / max(1, sum(x[2] for x in bought)),
                 (st.median(hrs) if hrs else 0), (hrs[int(.9 * (len(hrs) - 1))] if hrs else 0), profit, level(units, t1, lambda s: not fresh(s))))
for r in sorted(rows, reverse=True)[:12]:
    print(f"  {r[1][:18]:<18} | {r[2]/1000:>5.0f}K {r[3]/1000:>5.0f}K {r[4]/1000:>5.0f}K | {r[5]:>4} {r[6]:>4} {r[7]:>4} | {100*r[8]:>4.1f}% | {r[9]:>4.1f} h {r[10]:>5.1f} h | {r[11]/1000:>+6.0f}K | {r[12]/1000:>5.0f}K")
# ours by product
print("\nour fresh units, last 48 h, by product: bought | sold | expired | still held | median hours before sale | left per sold unit")
mine = [x for x in by[ME] if fresh(x[1]) and x[3] > t1 - H]
for sku, n in collections.Counter(x[1] for x in mine).most_common():
    v = [x for x in mine if x[1] == sku]; s = [x for x in v if x[5] == "sold"]
    print(f"  {cat[sku]['name'][:22]:<22} {len(v):>3} | {len(s):>3} | {sum(1 for x in v if x[5]=='expired'):>2} | {sum(1 for x in v if x[5] is None):>2} | "
          f"{(st.median((x[4]-x[3])/3600 for x in s) if s else 0):>4.1f} h | {(st.mean(x[6]-x[7]-x[2] for x in s) if s else 0):>+7,.0f}")
lv = [level(by[ME], t1 - m * 600, fresh) for m in range(0, 288)]
print(f"\nour fresh stock at cost over 48 h (every 10 minutes): median {st.median(lv):,.0f}, 90% under {sorted(lv)[int(.9*len(lv))]:,.0f}, highest {max(lv):,.0f}; share of readings at 70,000 or more: {100*sum(x>=70000 for x in lv)/len(lv):.0f}%")
print("   by 6-hour block, newest first (average):", [round(st.mean(lv[i:i+36]) / 1000) for i in range(0, 288, 36)])
