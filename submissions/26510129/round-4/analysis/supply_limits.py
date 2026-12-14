#!/usr/bin/env python3
"""What stops us from buying more of a product? Read-only.

    python analysis/supply_limits.py <cache dir with ledger.json>

1. Distinct supply lots the window buyer declined in the last 24 h (logs/react.jsonl window_buyer observations,
   one lot = grade + cost + rounded hours, counted once), by reason, per product.
2. How long our units sat in stock before they sold (ledger supply time of the unit -> our sale), last 7 days.
3. The hours left at which the market certifies each grade, from every open settle in the ledger (A/B/C ranges).
Made 12-05 03:00 to see whether eggs run out for lack of target or for the buying rules.
"""
import collections, json, sys, time

C = sys.argv[1].rstrip("/")
R4 = __file__.rsplit("/analysis/", 1)[0]
NOW = time.time()
SKUS = {"Gab7c8b3d": "계란 20구", "G5e1cf31d": "그릭요거트 400g×2", "Ge0830546": "흰우유 200mL×24", "Ge7c7a1f6": "크리넥스 24롤",
        "G08f8a849": "새청무 쌀 5kg", "G0011e806": "소화가잘되는우유 24팩", "G6e208aec": "삼겹살 500g", "G02f9f99c": "총각김치 2kg"}

R = [json.loads(l) for l in open(R4 + "/logs/react.jsonl", encoding="utf-8") if l.strip()]
W = [r for r in R if r.get("action") == "window_buyer" and r.get("ts", 0) > NOW - 86400]
print(f"## 1. lots declined by the window buyer, last 24 h ({len(W)} calls)")
for sku, name in SKUS.items():
    seen, bought = {}, 0
    for r in W:
        try:
            o = json.loads(r["observation"])["result"]
        except (ValueError, KeyError, TypeError):
            continue
        bought += sum(1 for b in o.get("bought", []) if isinstance(b, dict) and b.get("sku") == sku)
        for d in o.get("declined", []):
            if isinstance(d, dict) and d.get("sku") == sku:
                seen[(d.get("grade"), d.get("cost"), round(d.get("hours_left") or 0))] = d.get("why")
    by = collections.defaultdict(list)
    for k, why in seen.items():
        by[why].append(k)
    print(f"- {name}: bought {bought}; declined " + ", ".join(f"{w} {len(v)}" for w, v in by.items()))
    for w in ("최대 원가 초과", "남은 시간 부족"):
        if by.get(w):
            print(f"    {w}: " + " ".join(f"{g}{c}/{h}h" for g, c, h in sorted(by[w])))

L = [e for e in json.load(open(C + "/ledger.json", encoding="utf-8")) if e.get("round") == 4]
sup_t = {}
for e in L:
    if e["kind"] == "supply" and e["data"].get("shop") == "jiseokkk":
        for u in e["data"].get("units", []):
            sup_t[u] = e["ts"]
sales = [json.loads(l) for l in open(R4 + "/logs/sales.jsonl", encoding="utf-8") if l.strip()]
print("\n## 2. hours a unit sat in our stock before it sold, last 7 days")
for sku, name in SKUS.items():
    hold = sorted((s["ts"] - sup_t[s["unit"]]) / 3600 for s in sales
                  if s["sku"] == sku and s["ts"] > NOW - 7 * 86400 and s["unit"] in sup_t)
    if hold:
        q = lambda p: hold[int(p * (len(hold) - 1))]
        print(f"- {name}: {len(hold)} sales, median {q(.5):.1f} h, p75 {q(.75):.1f}, p90 {q(.9):.1f}, max {hold[-1]:.1f}")

print("\n## 3. hours left at sale by certified grade, all shops' open settles")
for sku, name in SKUS.items():
    g = collections.defaultdict(list)
    for e in L:
        d = e["data"]
        if e["kind"] == "settle" and d.get("sku") == sku and d.get("expires_at") and d.get("grade"):
            g[d["grade"]].append((d["expires_at"] - e["ts"]) / 3600)
    if g:
        print(f"- {name}: " + ", ".join(f"{k} {min(v):.1f}-{max(v):.1f} h (n {len(v)})" for k, v in sorted(g.items())))
