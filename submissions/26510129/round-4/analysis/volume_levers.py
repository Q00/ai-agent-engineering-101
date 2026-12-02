#!/usr/bin/env python3
"""Where could 마을곳간 sell more without cutting its margin? Market-wide 24 h, read-only.

    python volume_levers.py <cache dir> <round-4 dir>

A. Words our customers asked for that we do not carry: matching catalog SKUs, market units sold in 24 h,
   median sale price, median supply cost a unit, units expired, and what one sale would leave us.
B. Our plan products: our price against the market median, our units against the market's.
C. Our "없습니다" answers for products we do carry (empty shelf), 24 h.
"""
import collections, json, re, statistics as st, sys, time

C, R = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
L = [e for e in json.load(open(C + "/ledger.json")) if e.get("round") == 4]
cat = {c["sku"]: c for c in json.load(open(C + "/catalog.json"))}
plan = {k: v for k, v in json.load(open(R + "/plan.json")).items() if isinstance(v, dict) and "short" in v}
t1 = L[-1]["ts"]
DAY = t1 - 86400
FIXED = 415          # shop fee + gas a unit, measured 11-30 (about 3.5% fee + ~205 gas per lot)

sold, price, cost, expired = (collections.defaultdict(list) for _ in range(4))
for e in L:
    if e["ts"] < DAY:
        continue
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku"):
        sold[d["sku"]].append(d["shop"])
        price[d["sku"]].append(d["amount"])
    elif e["kind"] == "supply" and d.get("qty"):
        cost[d["sku"]] += [d["total"] / d["qty"]] * d["qty"]
    elif e["kind"] == "expire":
        for s in d.get("skus", []):
            expired[s].append(d["cost"] / max(1, len(d["skus"])))


def f(x):
    return '-' if x is None else f'{round(x):,}'


def row(sku):
    n, p, c = len(sold[sku]), price[sku], cost[sku]
    mp = st.median(p) if p else None
    mc = st.median(c) if c else None
    left = mp * 0.965 - mc - 205 if mp and mc else None
    return n, mp, mc, len(expired[sku]), left


WORDS = {"세탁세제": r"세탁세제|세탁 세제|액체세제|가루세제|세제", "두유": r"두유", "반찬": r"반찬|김치|장아찌|젓갈|나물",
         "채소": r"채소|양파|대파|감자|당근|배추|오이|애호박|상추", "치약": r"치약", "과일": r"사과|바나나|귤|배 |딸기|포도|과일",
         "생선": r"고등어|갈치|생선|연어|오징어|삼치", "빵": r"식빵|빵|베이글", "과자": r"과자|스낵", "커피": r"커피",
         "우유 소포장": r"우유", "계란 소포장": r"계란|달걀"}
print(f"ledger to {time.strftime('%m-%d %H:%M', time.localtime(t1 - 395))}; one sale leaves = median price x 0.965 - median supply cost - 205 gas\n")
print("## A. Asked for, not carried: best-selling matching SKUs in the market, 24 h")
for w, rx in WORDS.items():
    hits = [s for s in cat if re.search(rx, cat[s]["name"]) and s not in plan]
    hits = sorted(hits, key=lambda s: -len(sold[s]))[:4]
    hits = [s for s in hits if sold[s] or cost[s]]
    print(f"\n### {w}: {sum(len(sold[s]) for s in cat if re.search(rx, cat[s]['name']) and s not in plan)} units sold in all matching SKUs")
    for s in hits:
        n, mp, mc, ex, left = row(s)
        shops = collections.Counter(sold[s]).most_common(1)
        print(f"- {cat[s]['name'][:38]} | list {cat[s]['list_price']:,} | shelf {cat[s].get('shelf_hours')} h | sold {n} "
              f"| median price {f(mp)} | supply cost {f(mc)} | expired {ex} | leaves {f(left)}")

print("\n## B. Our plan products against the market, 24 h")
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
for s, p in plan.items():
    n, mp, mc, ex, left = row(s)
    ours = sum(url2name.get(u.rstrip("/")) == "jiseokkk" for u in sold[s])
    print(f"- {p['short']:<16} target {p['target']} | our B {f(p['price'].get('B'))} A {f(p['price'].get('A'))} | market median "
          f"{f(mp)} | market sold {n} (unsealed) | ours among them {ours} | supply cost {f(mc)} | expired {ex}")

print("\n## C. 'not in stock' answers for products we carry, 24 h")
talk = [json.loads(l) for l in open(R + "/logs/talk.jsonl") if l.strip()]
now = time.time()
miss = collections.Counter()
for r in talk:
    if r.get("ts", 0) < now - 86400 or "owner" in str(r.get("from")):
        continue
    for line in str(r.get("reply")).splitlines():
        m = re.match(r"(.+?): 지금 없습니다", line)
        if m:
            miss[m.group(1)] += 1
        m = re.match(r"(.+?): 다른 손님이 결제 중", line)
        if m:
            miss[m.group(1) + " (결제 중)"] += 1
for k, v in miss.most_common(20):
    print(f"- {k}: {v}")
