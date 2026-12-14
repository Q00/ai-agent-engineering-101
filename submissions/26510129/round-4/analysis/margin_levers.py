#!/usr/bin/env python3
"""Where can the non-rice products leave more? Per product: price, cost, shelf and supply, side by side. Read-only.

    python analysis/margin_levers.py <ledger cache json> [hours=72] > analysis/margin_levers-$(date +%m%d-%H%M).txt

Per plan product with target > 0 (rice left out), over the last <hours>:
  a. each (grade, price) we quoted: first and last time, distinct customers quoted -> paid within 20 min (our ledger
     settles, so the sales.jsonl lag does not matter), and what a sale at that price left (sales.jsonl);
  b. where the unpaid went: the same customer's settle at another shop within 30 min (shop, item and amount if open);
  c. shelf: share of complete stock reads with 0 / 1 / 2+ units, customers answered "지금 없습니다";
  d. supply: quotes by grade with cost quartiles, bought, declined by reason;
  e. market, 24 h: other shops' open settles for the SKU by grade (count, median) and their supply units.
Clocks: talk/react server time; sales.jsonl market time (server + 395 s); ledger market time (server + 457 s now).
Made 12-07 16:0x for the user's "시장 점유가 높은 우유 등에서 우리가 더 남겨 먹을 수는 없어?" (report only).
"""
import collections, json, re, statistics, sys, time

ME, RICE = "jiseokkk", "G08f8a849"
C, HOURS = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 72
NOW = time.time(); T0 = NOW - HOURS * 3600
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
med = lambda v: statistics.median(v) if v else 0
plan = json.load(open("plan.json"))
prods = {k: v for k, v in plan.items() if isinstance(v, dict) and v.get("target", 0) > 0 and k != RICE}

L4 = [r for r in json.load(open(C)) if r.get("round") == 4]
LSK = 457
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
orders = {r["data"]["order"]: r["data"].get("buyer") for r in L4 if r["kind"] == "order"}
settles = collections.defaultdict(list)          # buyer -> [(server ts, shop, item, grade, amount)]
for r in L4:
    if r["kind"] == "settle" and r["ts"] - LSK >= T0 - 3600:
        d = r["data"]
        settles[d.get("buyer") or orders.get(d.get("order"))].append((r["ts"] - LSK, shop(d), d.get("item"), d.get("grade"), d.get("amount")))
edge = L4[-1]["ts"] - LSK - 1200

sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
talk = [t for t in (json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip()) if T0 <= t["ts"] < edge]
Q = re.compile(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧")
short2sku = {v.get("short"): k for k, v in plan.items() if isinstance(v, dict)}

quotes = collections.defaultdict(lambda: collections.defaultdict(dict))   # sku -> (g, price) -> {(cust, hour): ts}
none = collections.defaultdict(set)
for t in talk:
    rep = t.get("reply") or ""
    m = Q.search(rep)
    if m and m.group(1) in short2sku:
        quotes[short2sku[m.group(1)]][(m.group(2), int(m.group(3).replace(",", "")))].setdefault((t["from"], int(t["ts"] // 3600)), t["ts"])
    for s, k in short2sku.items():
        if s and (s + ": 지금 없습니다") in rep:
            none[k].add((t["from"], int(t["ts"] // 3600)))

reads = []
for l in open("logs/react.jsonl", encoding="utf-8"):
    if '"shop_ops_read"' not in l and '"window_buyer"' not in l:
        continue
    try:
        d = json.loads(l)
    except ValueError:
        continue
    if d["ts"] < T0:
        continue
    reads.append(d)
stock_reads = []
for d in reads:
    if d.get("action") == "shop_ops_read":
        try:
            st = json.loads(d.get("observation") or "")["result"]["stock"]
        except (ValueError, KeyError, TypeError):
            continue
        stock_reads.append(collections.Counter(u.get("sku") for u in st))
SUP = re.compile(r'\{"sku": "(G[0-9a-f]+)", "short": "[^"]*", "grade": "([ABC])", "cost": (\d+), "hours_left": (?:[0-9.]+|null)(?:, "why": "([^"]*)")?\}')

print(f"# margin levers, last {HOURS:.0f} h ({hm(T0)} -> {hm(NOW)}); {len(stock_reads)} complete stock reads")
for sku, p in sorted(prods.items(), key=lambda kv: -sum(1 for s in sales if s["sku"] == kv[0] and s["ts"] - 395 >= T0)):
    mine = [s for s in sales if s["sku"] == sku and s["ts"] - 395 >= T0]
    left = lambda s: s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
    print(f"\n## {p.get('short')} ({sku})  plan: price {p.get('price')} max cost {p.get('max_cost')} target {p.get('target')} buy {p.get('buy', 'all priced')} min_hours {p.get('min_hours')}")
    print(f"sold {len(mine)} ({len(mine) / HOURS * 24:.1f}/day), left {sum(map(left, mine)):,.0f} ({sum(map(left, mine)) / HOURS * 24:,.0f}/day)")
    print("a. by quoted grade and price:")
    lost = collections.Counter(); lost_amt = []
    for (g, pr), qd in sorted(quotes[sku].items(), key=lambda x: -len(x[1])):
        paid = 0
        for (c, _), ts in qd.items():
            ss = settles.get(c, [])
            if any(s[1] == ME and ts - 60 <= s[0] <= ts + 1200 for s in ss):
                paid += 1
            else:
                for s in ss:
                    if s[1] != ME and ts - 60 <= s[0] <= ts + 1800:
                        lost[(s[1], "same item" if s[2] == sku else ("sealed" if not s[2] else "other item"))] += 1
                        if s[2] == sku and s[4]:
                            lost_amt.append(int(s[4]))
        rows = [s for s in mine if s["ledger_data"].get("grade") == g and s["price"] == pr]
        ts_all = list(qd.values())
        print(f"   {g} {pr:>7,}: quoted {len(qd):3d} paid {paid:3d} ({paid / len(qd):4.0%})  {hm(min(ts_all))} .. {hm(max(ts_all))}"
              + (f"  | sold {len(rows)}, left {statistics.mean(map(left, rows)):,.0f} each, cost median {med([s.get('unit_cost') or 0 for s in rows]):,.0f}" if rows else ""))
    print("b. unpaid customers' settles elsewhere within 30 min: " + (", ".join(f"{k[0]} {k[1]} {v}" for k, v in lost.most_common(6)) or "none")
          + (f"; same-item prices there median {med(lost_amt):,.0f}" if lost_amt else ""))
    if stock_reads:
        lv = collections.Counter(min(r.get(sku, 0), 2) for r in stock_reads)
        print(f"c. shelf: 0 units {lv[0] / len(stock_reads):.0%}, 1 unit {lv[1] / len(stock_reads):.0%}, 2+ {lv[2] / len(stock_reads):.0%} of reads; customers told '지금 없습니다': {len(none[sku])}")
    cq = collections.defaultdict(list); bought = collections.Counter(); why = collections.Counter()
    for d in reads:
        if d.get("action") != "window_buyer":
            continue
        o = d.get("observation") or ""
        head, _, tail = o.partition('"declined"')
        for s, g, c, w in SUP.findall(head):
            if s == sku:
                cq[g].append(int(c)); bought[g] += 1
        for s, g, c, w in SUP.findall(tail):
            if s == sku:
                cq[g].append(int(c)); why[(g, w)] += 1
    print("d. supply quotes: " + "; ".join(
        f"{g} {len(v)} (cost p25 {sorted(v)[len(v) // 4]:,} median {med(v):,.0f} p75 {sorted(v)[len(v) * 3 // 4]:,}; bought {bought[g]})" for g, v in sorted(cq.items()))
          + " | declined: " + (", ".join(f"{g} {w} {n}" for (g, w), n in why.most_common(6)) or "none"))
    mk = collections.defaultdict(list); sup = collections.Counter()
    for r in L4:
        d = r["data"]
        if r["ts"] < L4[-1]["ts"] - 86400:
            continue
        if r["kind"] == "settle" and d.get("item") == sku and shop(d) != ME and d.get("amount"):
            mk[d.get("grade") or "?"].append((int(d["amount"]), shop(d)))
        if r["kind"] == "supply" and d.get("sku") == sku:
            sup[shop(d)] += max(1, d.get("qty", 1))
    tot = sum(sup.values())
    print("e. market 24 h, other shops' open sales: " + ("; ".join(
        f"{g} n{len(v)} median {med([a for a, _ in v]):,.0f} ({', '.join(f'{s} {n}' for s, n in collections.Counter(s for _, s in v).most_common(3))})" for g, v in sorted(mk.items())) or "none")
          + f" | supply units bought: all shops {tot}, ours {sup.get(ME, 0)}" + (f" ({sup.get(ME, 0) / tot:.0%}); others: " + ", ".join(f"{s} {n}" for s, n in sup.most_common(5) if s != ME) if tot else ""))
