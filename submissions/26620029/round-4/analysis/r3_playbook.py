"""Round 3 market-wide economics per category, price tier and SKU, for the Round 4 playbook.

usage: python3 r3_playbook.py ledger72.jsonl catalog.json OUTDIR
Joins units: supply (cost per unit = total / qty) -> settle (price, grade, warranty) -> broken (refund) / expire (food
loss), and result rows (stars per shop and item). Net per sale subtracts refunds and the Round 4 shop-side fee
(1% of price + 210 credits, ROUND4.md). Writes OUTDIR/categories.json and OUTDIR/skus.json.
"""
import collections
import json
import sys

FEE_RATE, FEE_FIXED = 0.01, 210
TIERS = [(50_000, "<5만"), (200_000, "5만~20만"), (1_000_000, "20만~100만"), (float("inf"), ">100만")]


def tier(list_price):
    return next(name for top, name in TIERS if list_price < top)


def main():
    ledger, catalog, outdir = sys.argv[1:4]
    cat = {c["sku"]: c for c in json.load(open(catalog, encoding="utf-8"))}
    ucost, sold, broke, expired = {}, {}, {}, collections.Counter()
    stars = collections.defaultdict(list)
    t0 = t1 = None
    for line in open(ledger, encoding="utf-8"):
        e = json.loads(line)
        d, k = e["data"], e["kind"]
        t0, t1 = t0 or e["ts"], e["ts"]
        if k == "supply" and d.get("qty"):
            for u in d.get("units") or []:
                ucost[u] = d["total"] / d["qty"]
        elif k == "settle" and d.get("sku") in cat:
            sold[d["unit"]] = (d["sku"], d["amount"], d.get("grade"), d.get("warranty_hours"), d["shop"])
        elif k == "broken":
            broke[d["unit"]] = d.get("refunded") or 0
        elif k == "expire":
            for u, s in zip(d.get("units") or [], d.get("skus") or []):
                expired[s] += ucost.get(u, 0)
        elif k == "result" and isinstance(d.get("receipt"), dict) and d.get("stars"):
            item = d["receipt"].get("item")
            if item in cat:
                stars[item].append(d["stars"])
    hours = (t1 - t0) / 3600

    def blank():
        return {"settles": 0, "paid": 0.0, "list": 0.0, "with_cost": 0, "margin": 0.0, "broken": 0, "refunded": 0.0,
                "shops": set(), "grades": collections.Counter(), "supplied_cost": 0.0, "expired_cost": 0.0}

    by_cat, by_tier, by_sku = (collections.defaultdict(blank) for _ in range(3))
    for u, (sku, amt, grade, wh, shop) in sold.items():
        c = cat[sku]
        keys = [(by_cat, ">".join(c["category"].split(">")[:2])), (by_tier, tier(c["list_price"])), (by_sku, sku)]
        for table, key in keys:
            a = table[key]
            a["settles"] += 1
            a["paid"] += amt
            a["list"] += c["list_price"]
            a["shops"].add(shop)
            a["grades"][grade] += 1
            if u in ucost:
                a["with_cost"] += 1
                a["margin"] += amt - ucost[u]
            if u in broke:
                a["broken"] += 1
                a["refunded"] += broke[u]
    for sku, lost in expired.items():
        c = cat.get(sku)
        if c:
            by_sku[sku]["expired_cost"] += lost
            by_cat[">".join(c["category"].split(">")[:2])]["expired_cost"] += lost

    def summary(a, extra=None):
        n = a["settles"]
        if not n:
            return None
        margin_per = a["margin"] / a["with_cost"] if a["with_cost"] else None
        refund_per = a["refunded"] / n
        paid_per = a["paid"] / n
        fee_per = FEE_RATE * paid_per + FEE_FIXED
        net = None if margin_per is None else margin_per - refund_per - fee_per - a["expired_cost"] / n
        out = {"settles_per_hour": round(n / hours, 1), "shops": len(a["shops"]),
               "avg_price": round(paid_per), "paid_over_list": round(a["paid"] / a["list"], 3),
               "margin_per_sale": None if margin_per is None else round(margin_per),
               "break_rate": round(a["broken"] / n, 3), "refund_per_sale": round(refund_per),
               "expired_cost_per_sale": round(a["expired_cost"] / n),
               "r4_fee_per_sale": round(fee_per),
               "net_per_sale_after_r4_fee": None if net is None else round(net),
               "net_per_hour_market": None if net is None else round(net * n / hours),
               "net_over_cost": None if net is None or margin_per is None or paid_per - margin_per <= 0
               else round(net / (paid_per - margin_per), 3),
               "grades": dict(a["grades"])}
        if extra:
            out.update(extra)
        return out

    cats = {k: summary(v) for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1]["settles"]) if v["settles"] >= 30}
    tiers = {name: summary(by_tier[name]) for _, name in TIERS if by_tier[name]["settles"]}
    skus = []
    for sku, a in by_sku.items():
        if a["settles"] < 10:
            continue
        s = summary(a, {"sku": sku, "name": cat[sku]["name"][:60], "category": cat[sku]["category"],
                        "list_price": cat[sku]["list_price"], "kind": cat[sku]["kind"],
                        "stars": round(sum(stars[sku]) / len(stars[sku]), 2) if stars[sku] else None})
        skus.append(s)
    good = [s for s in skus if s["net_per_sale_after_r4_fee"] is not None and s["net_per_sale_after_r4_fee"] > 0
            and s["shops"] >= 3 and s["settles_per_hour"] >= 3 and s["break_rate"] < 0.08]
    # fast: cheaper than 20만, ranked by net per credit of cost (capital turns fast, no breakage for food)
    fast = sorted((s for s in good if s["list_price"] < 200_000), key=lambda s: -(s["net_over_cost"] or 0))
    # high: 20만 and up, ranked by market net an hour; they tie up capital and carry breakage refunds
    high = sorted((s for s in good if s["list_price"] >= 200_000), key=lambda s: -s["net_per_hour_market"])
    good = fast[:50] + high[:15]
    bad = [s for s in skus if s["net_per_sale_after_r4_fee"] is not None and
           (s["net_per_sale_after_r4_fee"] <= 0 or s["break_rate"] >= 0.08)]
    bad.sort(key=lambda s: s["net_per_hour_market"])
    meta = {"source": "Round 3 public ledger, market-wide, all shops",
            "window_kst": "2026-11-15 00:00 ~ 2026-11-18 00:00", "hours": round(hours, 1),
            "settles": len(sold), "units_with_known_cost": sum(1 for u in sold if u in ucost),
            "r4_fee": "shop side 1% of price + 210 credits per sale (ROUND4.md); breakage refunds do not return fees",
            "caveat": "Round 4 catalog, customers and prices may differ; use as a prior and re-check with live data."}
    json.dump({"meta": meta, "price_tiers": tiers, "categories": cats}, open(f"{outdir}/categories.json", "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"meta": meta,
               "how_to_read": "stock_first.fast: under 20만 list, ranked by net_over_cost (net after R4 fee and refunds "
                              "per credit of unit cost). stock_first.high: 20만 and up, ranked by market net an hour; "
                              "they tie up capital and carry breakage refunds (fees are not returned). avoid: net <= 0 "
                              "after the R4 fee, or break_rate >= 0.08.",
               "stock_first": {"fast": fast[:50], "high": high[:15]}, "avoid": bad[:40]},
              open(f"{outdir}/skus.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False))
    for name, s in tiers.items():
        print(name, {k: s[k] for k in ("settles_per_hour", "avg_price", "margin_per_sale", "break_rate",
                                       "refund_per_sale", "net_per_sale_after_r4_fee", "net_per_hour_market")})
    print("--- categories")
    for name, s in cats.items():
        print(name, s["settles_per_hour"], s["avg_price"], s["margin_per_sale"], s["break_rate"],
              s["net_per_sale_after_r4_fee"], s["net_per_hour_market"])
    print("--- fast", len(fast), "high", len(high), "avoid", len(bad))
    for s in fast[:10] + high[:5]:
        print(s["sku"], s["name"][:28], s["list_price"], s["settles_per_hour"], s["shops"], s["net_per_sale_after_r4_fee"],
              s["net_over_cost"], s["break_rate"], s["stars"])
    for s in bad[:5]:
        print("avoid", s["sku"], s["name"][:28], s["list_price"], s["net_per_sale_after_r4_fee"], s["break_rate"])


if __name__ == "__main__":
    main()
