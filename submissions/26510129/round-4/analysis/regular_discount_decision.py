#!/usr/bin/env python3
"""Keep or drop the regulars' 3% (shop_handler v20, live 12-03 00:26:42 KST)? Read-only.

    python analysis/regular_discount_decision.py <cache dir with ledger.json>

AFTER = v20 live until now; BEFORE = the same number of hours just before it (v19). Four tests:

1. Difference in differences on checkouts paid within 7 min: regulars get the 3%, first-time customers do not, so a
   working discount raises the regulars' paid share against the first-timers' from BEFORE to AFTER.
2. Coming back: share of purchases followed by another purchase from us by the same customer within 24 h. BEFORE
   cohort = purchases 48-24 h before v20 (the 24 h after them are all v19); AFTER cohort = purchases from v20 until
   24 h ago (the 24 h after them are all v20).
3. Where unpaid checkouts went: a customer who got our checkout, did not pay us within 30 min, and bought the same SKU
   in another shop within 60 min (open settles of the public ledger; sealed ones hide buyer and SKU). Their price
   against ours: a 3% cut can only win the ones who paid at most 3% less elsewhere.
4. Cost: plan price minus price over AFTER, per product and per day, and the extra sales a day that would pay for it.

Changes inside BEFORE that also move the numbers: egg prices 12-01 16:48/17:02, 총각김치 added 12-01 20:02,
egg/milk targets up 12-02 20:48.
"""
import collections, json, re, sys, time, urllib.request

MARKET = "https://market.ourolabs.ai"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
T_V20 = time.mktime(time.strptime("2026-12-03 00:26:42", "%Y-%m-%d %H:%M:%S"))
NOW = time.time()
D = NOW - T_V20
B0, B1, A0, A1 = T_V20 - D, T_V20, T_V20, NOW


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
other = collections.defaultdict(list)             # buyer -> [(t server, sku, amount, shop)] of open settles elsewhere
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku") and d.get("buyer"):
        shop = url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
        if shop != "jiseokkk":
            other[d["buyer"]].append((e["ts"] - SKEW, d["sku"], d["amount"], shop))

plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
short2sku = {v["short"]: k for k, v in plan.items()}
sales = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s["ledger_data"].get("buyer")
    s["grade"] = s["ledger_data"].get("grade")
first = {}
for s in sales:
    first.setdefault(s["buyer"], s["t"])
talk = [r for r in jl(R4 + "/logs/talk.jsonl") if "owner" not in str(r.get("from"))]


def checkout_item(reply):
    m = re.search(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧", reply)
    if not m:
        return None
    name = m.group(1).strip()
    sku = short2sku.get(name) or next((k for s, k in short2sku.items() if name.startswith(s) or s.startswith(name)), None)
    return sku, m.group(2), int(m.group(3).replace(",", ""))


cos = []
for x in talk:
    rep = str(x.get("reply"))
    if "첨부한 결제서" not in rep:
        continue
    it = checkout_item(rep)
    paid7 = any(s["buyer"] == x["from"] and x["ts"] - 30 <= s["t"] <= x["ts"] + 420 for s in sales)
    paid30 = any(s["buyer"] == x["from"] and x["ts"] - 30 <= s["t"] <= x["ts"] + 1800 for s in sales)
    cos.append({"t": x["ts"], "who": x["from"], "reg": first.get(x["from"], 9e18) < x["ts"], "item": it,
                "paid7": paid7, "paid30": paid30})

pc = lambda a, b: f"{100 * a / b:.1f}%" if b else "-"
print(f"v20 live {time.strftime('%m-%d %H:%M', time.localtime(T_V20))} -> now {time.strftime('%m-%d %H:%M', time.localtime(NOW))} "
      f"= {D / 3600:.1f} h; BEFORE = {time.strftime('%m-%d %H:%M', time.localtime(B0))} -> v20\n")

# ---------- 0. totals and the market control
mk = lambda a, b: sum(1 for e in L if e["kind"] == "settle" and a <= e["ts"] - SKEW < b)
for name, a, b in (("BEFORE", B0, B1), ("AFTER", A0, A1)):
    W = [s for s in sales if a <= s["t"] < b]
    m = mk(a, b)
    print(f"{name:6}: {len(W)} sales, cash left {sum(s['cash_left'] for s in W):,.0f}, market settles {m:,}, our share {pc(len(W), m)}, "
          f"to regulars {pc(sum(first[s['buyer']] < s['t'] for s in W), len(W))}")

# ---------- 1. difference in differences on the paid share
print("\n## 1. checkouts paid within 7 min")
print("| | BEFORE | AFTER | change |\n|---|---:|---:|---:|")
res = {}
for grp, f in (("regulars (get 3% AFTER)", lambda c: c["reg"]), ("first-time (no discount)", lambda c: not c["reg"])):
    r = []
    for a, b in ((B0, B1), (A0, A1)):
        g = [c for c in cos if a <= c["t"] < b and f(c)]
        r.append((sum(c["paid7"] for c in g), len(g)))
    res[grp] = [p / n for p, n in r]
    print(f"| {grp} | {r[0][0]}/{r[0][1]} ({pc(*r[0])}) | {r[1][0]}/{r[1][1]} ({pc(*r[1])}) | {100 * (res[grp][1] - res[grp][0]):+.1f} pts |")
did = (res["regulars (get 3% AFTER)"][1] - res["regulars (get 3% AFTER)"][0]) - (res["first-time (no discount)"][1] - res["first-time (no discount)"][0])
reg_after = [c for c in cos if A0 <= c["t"] < A1 and c["reg"]]
print(f"difference in differences: {100 * did:+.1f} pts -> {did * len(reg_after) / (D / 86400):+.1f} sales a day "
      f"at {len(reg_after) / (D / 86400):.0f} regular checkouts a day")
print("\nby product, regulars only (BEFORE -> AFTER paid share):")
for sku in plan:
    r = []
    for a, b in ((B0, B1), (A0, A1)):
        g = [c for c in cos if a <= c["t"] < b and c["reg"] and c["item"] and c["item"][0] == sku]
        r.append((sum(c["paid7"] for c in g), len(g)))
    if r[0][1] + r[1][1] >= 10:
        print(f"- {plan[sku]['short']}: {r[0][0]}/{r[0][1]} ({pc(*r[0])}) -> {r[1][0]}/{r[1][1]} ({pc(*r[1])})")

# ---------- 2. coming back within 24 h
print("\n## 2. purchases followed by another purchase from us within 24 h")
for name, a, b in (("BEFORE cohort (48-24 h before v20)", T_V20 - 2 * 86400, T_V20 - 86400), ("AFTER cohort (v20 until 24 h ago)", T_V20, NOW - 86400)):
    P = [s for s in sales if a <= s["t"] < b]
    back = [s for s in P if any(o["buyer"] == s["buyer"] and s["t"] < o["t"] <= s["t"] + 86400 for o in sales)]
    fp = [s for s in P if first[s["buyer"]] == s["t"]]
    fback = [s for s in fp if s in back]
    rp, rback = len(P) - len(fp), len(back) - len(fback)
    print(f"- {name}: {len(back)}/{len(P)} ({pc(len(back), len(P))}); after a first purchase {len(fback)}/{len(fp)} ({pc(len(fback), len(fp))}); "
          f"after a repeat purchase {rback}/{rp} ({pc(rback, rp)})")

# ---------- 3. unpaid checkouts that went to another shop
print("\n## 3. unpaid checkouts (no payment to us within 30 min) and the same SKU bought elsewhere within 60 min")
for name, a, b in (("BEFORE", B0, B1), ("AFTER", A0, A1)):
    for grp in (True, False):
        U = [c for c in cos if a <= c["t"] < b and c["reg"] == grp and not c["paid30"] and c["item"]]
        went = []
        for c in U:
            sku, g, ours = c["item"]
            hit = [x for x in other.get(c["who"], []) if x[1] == sku and c["t"] <= x[0] <= c["t"] + 3600]
            if hit:
                went.append((ours, hit[0][2], hit[0][3]))
        within3 = [w for w in went if w[1] >= w[0] * 0.97]
        cheaper = [w for w in went if w[1] < w[0] * 0.97]
        print(f"- {name} {'regulars' if grp else 'first-time'}: {len(U)} unpaid; bought elsewhere {len(went)} "
              f"(cheaper by more than 3%: {len(cheaper)}, within 3% or dearer: {len(within3)}); "
              f"median price there vs ours: {sorted(round(100 * w[1] / w[0]) for w in went)[len(went) // 2] if went else '-'}%")
        for w in within3[:6]:
            print(f"    within 3%: ours {w[0]:,} there {w[1]:,} at {w[2]}")

# ---------- 4. cost
print("\n## 4. discount given AFTER (plan price of the grade - price, sales at int(p*.97)//10*10)")
cost = collections.Counter()
cnt = collections.Counter()
cash = 0
W = [s for s in sales if A0 <= s["t"] < A1]
for s in W:
    full = plan.get(s["sku"], {}).get("price", {}).get(s["grade"])
    if full and s["price"] == int(full * .97) // 10 * 10:
        cost[plan[s["sku"]]["short"]] += full - s["price"]
        cnt[plan[s["sku"]]["short"]] += 1
    cash += s["cash_left"]
days = D / 86400
tot = sum(cost.values())
print(f"total {tot:,} over {D / 3600:.1f} h = {tot / days:,.0f} a day; cash left a sale {cash / len(W):,.0f} -> the 3% pays only if it "
      f"brings {tot / days / (cash / len(W) + tot / len(W)):.1f} extra sales a day")
for k, v in cost.most_common():
    print(f"- {k}: {v:,} ({cnt[k]} sales, {v / days:,.0f} a day)")
left = (time.mktime(time.strptime("2026-12-15 21:00", "%Y-%m-%d %H:%M")) - NOW) / 86400
print(f"to 12-15 21:00 ({left:.1f} days) at this rate: {tot / days * left:,.0f}")
