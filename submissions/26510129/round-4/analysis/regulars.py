#!/usr/bin/env python3
"""Do customers come back, do they ask for discounts, and what would a regulars' price change? Read-only.

Sources: the public ledger (cache, refreshed), logs/talk.jsonl, logs/sales.jsonl.

    python analysis/regulars.py <cache folder>   (the folder analysis/standing.py --cache fills: ledger.json, and
    ledger-tail-now.json with the rows fetched since)
"""
import collections
import json
import os
import re
import statistics as st
import sys
import time
import urllib.request

MARKET = "https://market.ourolabs.ai"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
R4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = os.path.dirname(os.path.abspath(sys.argv[1].rstrip("/")))   # argv[1]: the cache folder of analysis/standing.py --cache
ME = "jiseokkk"


def get(path):
    with urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=90) as r:
        return json.load(r)


def lines(path):
    out = []
    for x in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def ledger():
    old = json.load(open(S + "/cache/ledger.json", encoding="utf-8"))
    tail = json.load(open(S + "/cache/ledger-tail-now.json", encoding="utf-8"))
    after = (tail or old)[-1]["seq"]
    while True:
        page = get(f"/api/ledger?after={after}")
        tail += page
        if len(page) < 500:
            break
        after = page[-1]["seq"]
    json.dump(tail, open(S + "/cache/ledger-tail-now.json", "w", encoding="utf-8"), ensure_ascii=False)
    return [e for e in old + tail if e.get("round") == 4]


L = ledger()
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda u: url2name.get((u or "").rstrip("/"), "?")
settles = [(e["ts"], shop_of(e["data"]["shop"]), e["data"]) for e in L if e["kind"] == "settle" and not e["data"].get("sealed")]
t_end = L[-1]["ts"]
print(f"ledger through {time.strftime('%m-%d %H:%M', time.localtime(t_end - SKEW))}; {len(settles)} open settles")

# ---------- 1. our customers: how many come back
ours = [(t, d) for t, s, d in settles if s == ME]
by_buyer = collections.defaultdict(list)
for t, d in ours:
    by_buyer[d["buyer"]].append((t, d))
n = len(by_buyer)
cnt = collections.Counter(min(len(v), 5) for v in by_buyer.values())
print(f"\n== 1. our buyers: {len(ours)} sales to {n} different customers")
print("   purchases per customer:", {(str(k) if k < 5 else '5+'): v for k, v in sorted(cnt.items())})
rep = [v for v in by_buyer.values() if len(v) > 1]
print(f"   customers who bought more than once: {len(rep)} ({100 * len(rep) / n:.0f}%), they made {sum(len(v) for v in rep)} of {len(ours)} sales "
      f"({100 * sum(len(v) for v in rep) / len(ours):.0f}%)")
gaps = [(b[0] - a[0]) / 3600 for v in rep for a, b in zip(v, v[1:]) if b[0] - a[0] > 1800]
if gaps:
    q = st.quantiles(gaps, n=4)
    print(f"   hours between two purchases of one customer (visits over 30 min apart): quartiles {q[0]:.1f} / {q[1]:.1f} / {q[2]:.1f}, n={len(gaps)}")
days = (t_end - min(t for t, _ in ours)) / 86400
print(f"   over {days:.1f} days")

# ---------- 2. how often does a household buy at all, and how many shops does it use
all_by = collections.defaultdict(list)
for t, s, d in settles:
    if d.get("buyer"):
        all_by[d["buyer"]].append((t, s, d))
cust = {b: v for b, v in all_by.items() if re.fullmatch(r"[가-힣]{2,4}-[0-9a-f]{4}", b)}
print(f"\n== 2. the village: {len(cust)} customers with at least one open purchase; purchases per customer median "
      f"{st.median(len(v) for v in cust.values()):.0f}, shops used median {st.median(len({s for _, s, _ in v}) for v in cust.values()):.0f}")
ourc = {b: v for b, v in cust.items() if any(s == ME for _, s, _ in v)}
share = [sum(s == ME for _, s, _ in v) / len(v) for v in ourc.values()]
print(f"   customers who ever bought from us: {len(ourc)} ({100 * len(ourc) / len(cust):.0f}% of the village); "
      f"our share of their purchases: median {100 * st.median(share):.0f}%, mean {100 * st.mean(share):.0f}%")

# ---------- 3. loyalty by product: after buying X from us, where is the next X bought
def fam(name):
    for k, f in (("새청무", "쌀(새청무)"), ("계란", "계란"), ("유정란", "계란"), ("그릭요거트", "요거트"), ("우유", "우유"), ("삼겹살", "삼겹살"),
                 ("칼국수", "칼국수"), ("크리넥스", "휴지")):
        if k in str(name):
            return f
    return None


print("\n== 3. the next purchase of the same product after buying it from us (any shop): product | next buys | again from us | our price | their price elsewhere (median)")
nxt = collections.defaultdict(list)
for b, v in cust.items():
    v = sorted(v, key=lambda x: x[0])
    for i, (t, s, d) in enumerate(v):
        f = fam(d.get("name"))
        if s != ME or not f:
            continue
        for t2, s2, d2 in v[i + 1:]:
            if fam(d2.get("name")) == f and t2 - t > 1800:
                nxt[f].append((s2 == ME, d["amount"], d2["amount"], (t2 - t) / 3600))
                break
for f, v in sorted(nxt.items(), key=lambda kv: -len(kv[1])):
    back = [x for x in v if x[0]]
    away = [x for x in v if not x[0]]
    print(f"   {f:<10} {len(v):>3} | {len(back):>3} ({100 * len(back) / len(v):.0f}%) | {st.median(x[1] for x in v):>7,.0f} | "
          f"{(st.median(x[2] for x in away) if away else 0):>7,.0f} | hours until the next buy, median {st.median(x[3] for x in v):.0f}")
# and the reverse: first-time rice buyers at our shop: had they bought rice elsewhere before
first = collections.Counter()
for b, v in cust.items():
    v = sorted(v, key=lambda x: x[0])
    seen_rice = False
    for t, s, d in v:
        if fam(d.get("name")) != "쌀(새청무)":
            continue
        if s == ME:
            first["bought rice elsewhere before" if seen_rice else "first rice purchase in the round"] += 1
            break
        seen_rice = True
print("   customers' first rice purchase from us:", dict(first))

# ---------- 4. discount talk in our conversations
talk = [r for r in lines(R4 + "/logs/talk.jsonl") if r.get("from") and "test" not in str(r["from"])]
sales = lines(R4 + "/logs/sales.jsonl")
paid = collections.defaultdict(list)
for x in sales:
    paid[(x.get("ledger_data") or {}).get("buyer")].append(x["ts"] - SKEW)
hag = re.compile(r"할인|깎|에누리|네고|싸게|저렴하게|조금만 더|덤으로|서비스로|쿠폰|단골|묶음가|세트가|두 개 사면|2개 사면|여러 개|가격 조정|가격을 낮|낮춰|맞춰 ?주")
exp = re.compile(r"비싸|비싼|부담|예산|다른 가게|더 싼|더 저렴|가격이 높|너무 높")
visits = []                                        # one visit = one customer's messages within 30 minutes
for r in sorted(talk, key=lambda r: (r["from"], r["ts"])):
    if visits and visits[-1]["from"] == r["from"] and r["ts"] - visits[-1]["end"] < 1800:
        visits[-1]["msgs"].append(r)
        visits[-1]["end"] = r["ts"]
    else:
        visits.append({"from": r["from"], "start": r["ts"], "end": r["ts"], "msgs": [r]})
for v in visits:
    text = " ".join(str(m.get("text")) for m in v["msgs"])
    v["checkout"] = any(re.search("첨부했습니다|첨부한 결제서", str(m.get("reply"))) for m in v["msgs"])
    v["paid"] = any(v["start"] - 60 <= t <= v["end"] + 600 for t in paid.get(v["from"], []))
    v["haggle"] = bool(hag.search(text))
    v["price_talk"] = bool(exp.search(text))
    v["before"] = sum(1 for t in paid.get(v["from"], []) if t < v["start"] - 60)
print(f"\n== 4. our conversations: {len(talk)} messages = {len(visits)} visits by {len({v['from'] for v in visits})} customers")


def row(label, vs):
    co = [v for v in vs if v["checkout"]]
    if not vs:
        return
    print(f"   {label:<46} visits {len(vs):>4} | got a checkout {len(co):>4} | paid {sum(v['paid'] for v in co):>4} "
          f"({100 * sum(v['paid'] for v in co) / max(1, len(co)):.0f}% of checkouts)")


row("all visits", visits)
row("first visit of a customer (no purchase before)", [v for v in visits if v["before"] == 0])
row("customer who bought from us before (1 time)", [v for v in visits if v["before"] == 1])
row("customer who bought from us before (2+ times)", [v for v in visits if v["before"] >= 2])
row("visit asks for a discount / a better price", [v for v in visits if v["haggle"]])
row("visit says expensive / budget / other shop", [v for v in visits if v["price_talk"]])
row("neither", [v for v in visits if not v["haggle"] and not v["price_talk"]])
c = collections.Counter(m.group(0) for r in talk for m in hag.finditer(str(r.get("text"))))
print("   discount words:", c.most_common(12))
c = collections.Counter(m.group(0) for r in talk for m in exp.finditer(str(r.get("text"))))
print("   price words:", c.most_common(8))
ex = [r for r in talk if hag.search(str(r.get("text")))]
print("   examples:")
for r in ex[-8:]:
    print("    -", time.strftime("%m-%d %H:%M", time.localtime(r["ts"])), str(r["text"])[:190].replace("\n", " "))
json.dump([{k: v[k] for k in ("from", "start", "end", "checkout", "paid", "haggle", "price_talk", "before")} for v in visits],
          open(S + "/cache/visits.json", "w"), ensure_ascii=False)
