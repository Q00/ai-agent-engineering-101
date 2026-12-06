#!/usr/bin/env python3
"""Rice B price test review (owner message 66: B 17,900 -> 18,400 at 12-06 17:48). Read-only; refreshes the ledger cache.

    python analysis/rice_price_review.py <ledger cache json> > analysis/rice_price_review-1207-$(date +%H%M).txt

1. Shelf-adjusted speed: analysis/rice_stock_rate.py over the test (B units only) and over the same clock hours
   (17:48 -> now) of the three days before, plus the 72 h baseline.
2. Customers: rice checkouts (talk.jsonl "첨부한 결제서: 새청무 쌀 5kg <g>등급 <price>크레딧") -> paid (sales.jsonl, same
   name part, up to 2 h after the window). Test vs 12-06 00:06-17:48 (17,900). Price words in their messages. For quoted
   customers who did not pay us: ledger order rows (buyer) joined to settle rows (order) -> where they paid within 3 h
   (sealed rows hide the item, so those show only the shop).
3. Market, same clock windows: open rice settle rows by shop (price), market rice supply units (never sealed, the only
   volume measure that covers sealed shops) and our share of them, our own rice sales.
4. Margin per rice sale at each price from sales.jsonl (price - unit_cost - shop_fee).
Clocks: talk/react are server time; sales and ledger ts are market time (server + 395 s).
Made 12-07 08:10 for the user's 01:4x ask "B 쌀 가격 올려도 될 지 안 될 지도 ... 분석해놔" (report only).
"""
import collections, json, re, statistics, subprocess, sys, time, urllib.request

RICE, ME, SKEW = "G08f8a849", "jiseokkk", 395
WATCH = ["정직한 Daintlab마트", "SUNGJINHO", "아마-ZONE", "yeonsong2", "lee-sungsoo", "seochanit"]
UA = {"user-agent": "market-study/1.0"}
C = sys.argv[1]
NOW = time.time()
P = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M"))
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
TEST0, PRE0 = P("2026-12-06 17:48"), P("2026-12-06 00:06")
SPAN = NOW - TEST0
DAYS = [(TEST0 - k * 86400, TEST0 - k * 86400 + SPAN) for k in (3, 2, 1, 0)]  # same clock hours, 12-03 .. test

print(f"# rice B price review, made {time.strftime('%m-%d %H:%M')}; test = B 18,400 since 12-06 17:48 ({SPAN / 3600:.1f} h)")

print("\n## 1. shelf-adjusted speed (analysis/rice_stock_rate.py)")
for a, b, g in [(TEST0, "now", "B"), (TEST0, "now", "ABC")] + [(a, fmt(b), "B") for a, b in DAYS[:3]] + \
               [(a, fmt(b), "ABC") for a, b in DAYS[:3]] + [(P("2026-12-03 17:48"), "2026-12-06 17:48", "ABC")]:
    out = subprocess.run([sys.executable, "analysis/rice_stock_rate.py", fmt(a), b, g], capture_output=True, text=True,
                         timeout=300).stdout.strip().splitlines()
    print(f"[{g}] " + "\n      ".join(out[-4:]))

L = json.load(open(C))
while True:
    page = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", headers=UA), timeout=90))
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
L4 = [r for r in L if r.get("round") == 4]
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
orders = {r["data"]["order"]: r["data"].get("buyer") for r in L4 if r["kind"] == "order"}
settles = [r for r in L4 if r["kind"] == "settle"]
by_buyer = collections.defaultdict(list)
for r in settles:
    b = r["data"].get("buyer") or orders.get(r["data"].get("order"))
    if b:
        by_buyer[b].append(r)

sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
rice_sales = [s for s in sales if s["sku"] == RICE]
talk = [json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip()]
Q = re.compile(r"첨부한 결제서: 새청무 쌀 5kg ([ABC])등급 ([\d,]+)크레딧")
PRICE_WORDS = re.compile(r"비싸|비싼|비쌉|비싸네|할인|깎|저렴|싸게|더 싼|가격이 높|너무 높")


def customers(a, b):
    quoted, first = collections.defaultdict(set), {}
    for t in talk:
        if a <= t["ts"] < b:
            m = Q.search(t.get("reply") or "")
            if m:
                key = (m.group(1), int(m.group(2).replace(",", "")))
                quoted[key].add(t["from"]); first.setdefault(t["from"], t["ts"])
    paid = {(s["ledger_data"].get("buyer") or "").split("-")[0] for s in rice_sales if a <= s["ts"] - SKEW < b + 7200}
    return quoted, first, paid


print("\n## 2. customers: rice checkouts -> paid (distinct customers)")
for name, a, b in (("17,900 (12-06 00:06-17:48)", PRE0, TEST0), ("18,400 test (12-06 17:48-now)", TEST0, NOW)):
    quoted, first, paid = customers(a, b)
    print(f"{name}:")
    for key in sorted(quoted):
        q = quoted[key]; p = {c for c in q if c.split("-")[0] in paid}
        print(f"  {key[0]} {key[1]:,}: quoted {len(q)}, paid {len(p)} ({len(p) / len(q):.0%})")
    allq = set().union(*quoted.values()) if quoted else set()
    unpaid = sorted(c for c in allq if c.split("-")[0] not in paid)
    pw = [t for t in talk if a <= t["ts"] < b and t["from"] in allq and PRICE_WORDS.search(t.get("text", ""))]
    print(f"  price words from quoted customers: {len(pw)}")
    for t in pw[:4]:
        print(f"    {hm(t['ts'])} {t['from']}: {t['text'][:110]}")
    print(f"  unpaid {len(unpaid)}; where they paid within 3 h after our first quote:")
    for c in unpaid:
        t0 = first[c] + SKEW
        hits = [r for r in by_buyer.get(c, []) if t0 - 60 <= r["ts"] <= t0 + 3 * 3600]
        desc = []
        for r in hits:
            d = r["data"]
            if d.get("item"):
                desc.append(f"{shop(d)} {'RICE' if d['item'] == RICE else d['item']} {d.get('grade', '')} {d.get('amount')}")
            else:
                desc.append(f"{shop(d)} (sealed)")
        print(f"    {hm(first[c])} {c}: " + (", ".join(desc) if desc else "no payment anywhere"))

print("\n## 3. market, same clock hours (17:48 + span) each day")
for a, b in DAYS:
    m0, m1 = a + SKEW, b + SKEW
    rs = [r for r in settles if m0 <= r["ts"] < m1 and r["data"].get("item") == RICE]
    hidden = sum(1 for r in settles if m0 <= r["ts"] < m1 and not r["data"].get("item"))
    sup = collections.Counter()
    for r in L4:
        if r["kind"] == "supply" and m0 <= r["ts"] < m1 and r["data"].get("sku") == RICE:
            sup[r["data"].get("shop")] += max(1, r["data"].get("qty", 1))
    ours = [s for s in rice_sales if m0 <= s["ts"] < m1]
    hi = [r for r in rs if (r["data"].get("amount") or 0) >= 16000]
    tot = sum(sup.values())
    print(f"{hm(a)} -> {hm(b)}: our rice sold {len(ours)} (median {statistics.median([s['price'] for s in ours]) if ours else 0:,.0f}); "
          f"open rice settles {len(rs)} (>=16,000: {len(hi)}), sealed settles of all items {hidden}; "
          f"rice supply units {tot}, ours {sup.get(ME, 0)} ({sup.get(ME, 0) / tot:.0%})" if tot else "")
    byshop = collections.defaultdict(list)
    for r in rs:
        byshop[shop(r["data"])].append(r["data"].get("amount"))
    print("   open rice prices by shop: " + "; ".join(
        f"{k} n{len(v)} med {statistics.median(v):,.0f}" for k, v in sorted(byshop.items(), key=lambda x: -len(x[1]))[:8]))
    print("   rice supply by watched shop: " + ", ".join(f"{k} {sup.get(k, 0)}" for k in [ME] + WATCH))

print("\n## 4. margin per rice sale (price - unit_cost - shop_fee), sales.jsonl")
for name, a, b in (("17,900 period 12-03 17:48-12-06 17:48", P("2026-12-03 17:48"), TEST0), ("18,400 test", TEST0, NOW)):
    rows = [s for s in rice_sales if a <= s["ts"] - SKEW < b]
    by = collections.defaultdict(list)
    for s in rows:
        by[(s["ledger_data"].get("grade"), s["price"])].append(s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0))
    print(f"{name}: " + "; ".join(f"{g} {p:,} n{len(v)} margin mean {statistics.mean(v):,.0f}" for (g, p), v in sorted(by.items(), key=lambda x: -len(x[1]))[:5]))

print("\n## 5. evening (17:48-24:00) + night (00:00-same clock) rice sales by shop, open settles (ours from sales.jsonl)")
for a, b in DAYS:
    mid = time.mktime(time.strptime(time.strftime("%Y-%m-%d", time.localtime(b)) + " 00:00", "%Y-%m-%d %H:%M"))
    def cnt(n, x, y):
        if n == ME:
            return sum(1 for s in rice_sales if x <= s["ts"] - SKEW < y)
        return sum(1 for r in settles if r["data"].get("item") == RICE and shop(r["data"]) == n and x <= r["ts"] - SKEW < y)
    print(f"{hm(a)}: " + " | ".join(f"{n[:10]} {cnt(n, a, mid)}+{cnt(n, mid, b)}" for n in [ME] + WATCH[:4]))
ys = [r for r in settles if r["data"].get("item") == RICE and shop(r["data"]) == "yeonsong2"]
print(f"yeonsong2 rice: first sale {hm(ys[0]['ts'] - SKEW) if ys else '-'}, total {len(ys)}, grade/price "
      f"{collections.Counter((r['data'].get('grade'), r['data'].get('amount')) for r in ys).most_common(4)}")
hi = [r for r in settles if r["data"].get("item") == RICE and r["ts"] - SKEW >= TEST0 and (r["data"].get("amount") or 0) >= 16000]
print(f">=16,000 open rice sales in the test window by shop: {collections.Counter(shop(r['data']) for r in hi).most_common(6)}")
