"""Compare public settlements and supply costs over a complete 24-hour window."""
from collections import Counter, defaultdict
from statistics import mean, median

from item_economics import DAY, net_sale
from market_metrics import finite_amount, ours, OURS


def measure(events, end, board, shops, economics=None, *, stock_at=None):
    start = end - DAY
    unique = {e["seq"]: e for e in events if e["ts"] < end}
    if not unique or min(e["ts"] for e in unique.values()) > start:
        return {}

    aliases = {
        e["data"]["url"].rstrip("/"): e["data"]["name"] for e in unique.values()
        if e["kind"] == "join" and e["data"].get("url") and e["data"].get("name")
    }
    aliases.update({s["url"].rstrip("/"): s["name"] for s in shops if s.get("url") and s.get("name")})
    stocks = {s["name"]: s["stock"] for s in shops if s.get("name") and isinstance(s.get("stock"), dict)}
    ranked = [s for s in board if s.get("name") and isinstance(s.get("rank"), int)]
    top = [s["name"] for s in sorted(ranked, key=lambda row: row["rank"])[:10]]
    own_stockout = {r["sku"]: r.get("stockout_h") for r in (economics or {}).get("products", [])}
    sales, supplied_by, supplied_all = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    amounts = defaultdict(list)
    cash, sealed, unpriced = Counter(), Counter(), Counter()
    names = {}
    for e in unique.values():
        kind, d = e["kind"], e["data"]
        if e["ts"] < start or kind not in ("supply", "settle") or not d.get("shop"):
            continue
        raw = str(d["shop"]).rstrip("/")
        shop = OURS if ours(d) else aliases.get(raw, raw)
        sku = d.get("sku")
        if kind == "supply":
            total = d.get("total")
            qty = d.get("qty")
            if isinstance(total, (int, float)):
                cash[shop] -= total
                if sku and isinstance(qty, int) and qty > 0:
                    for cost in (supplied_by[shop, sku], supplied_all[sku]):
                        cost["total"] += total
                        cost["qty"] += qty
            continue
        if d.get("sealed"):
            sealed[shop] += 1
            unpriced[shop] += 1
            continue
        amount = finite_amount(d)
        if amount is None:
            unpriced[shop] += 1
        else:
            cash[shop] += net_sale(amount)
        grade = d.get("grade")
        if sku and grade:
            sales[sku, grade][shop] += 1
            names.setdefault(sku, d.get("name") or sku)
            if amount is not None:
                amounts[sku, grade, shop].append(amount)

    def side(shop, sku, grade):
        prices = amounts[sku, grade, shop]
        supply = supplied_by[shop, sku]
        cost_data = supply or supplied_all[sku]
        cost = cost_data["total"] / cost_data["qty"] if cost_data["qty"] else None
        average = mean(prices) if prices else None
        snapshot = stocks.get(shop)
        return {
            "sales": sales[sku, grade][shop], "priced": len(prices), "mean_price": average,
            "median_price": median(prices) if prices else None, "estimated_unit_cost": cost,
            "cost_basis": ("shop_sku" if supply else "market_sku") if cost is not None else None,
            "cost_units": cost_data["qty"],
            "estimated_unit_margin": net_sale(average) - cost if average is not None and cost is not None else None,
            "supplied_sku_units": supply["qty"], "stock_sku_units": snapshot.get(sku, 0) if snapshot is not None else None,
            "own_sku_stockout_hours": own_stockout.get(sku) if shop == OURS else None,
        }

    comparisons = []
    for (sku, grade), sellers in sales.items():
        leaders = sorted((s for s in sellers if s != OURS), key=lambda s: (-sellers[s], s))[:3]
        own = side(OURS, sku, grade)
        for shop in sorted((set(leaders) | set(top)) - {OURS}):
            if not sellers[shop] and not own["sales"]:
                continue
            rival = side(shop, sku, grade)
            sales_gap = rival["sales"] - own["sales"]
            a, b = own["estimated_unit_margin"], rival["estimated_unit_margin"]
            margin_gap = b - a if a is not None and b is not None else None
            comparisons.append(dict(
                sku=sku, name=names[sku], grade=grade, shop=shop, own=own, rival=rival,
                sales_gap=sales_gap, estimated_unit_margin_gap=margin_gap,
                estimated_cash_contribution_gap=sales_gap * margin_gap if margin_gap is not None else None,
            ))
    comparisons.sort(key=lambda r: (
        r["estimated_cash_contribution_gap"] is None, -(r["estimated_cash_contribution_gap"] or 0),
        -r["sales_gap"], r["sku"], r["grade"], r["shop"],
    ))
    leader = top[0] if top else None
    visible_gap = cash[leader] - cash[OURS] if leader else None
    return {
        "start": start, "end": end, "stock_at": stock_at, "top": top, "products": comparisons,
        "leader": {
            "shop": leader, "own_visible_cash": cash[OURS], "leader_visible_cash": cash[leader] if leader else None,
            "visible_cash_gap": visible_gap,
            "cash_gap": visible_gap if leader and not (unpriced[OURS] or unpriced[leader]) else None,
            "own_unpriced": unpriced[OURS], "leader_unpriced": unpriced[leader] if leader else None,
        },
        "sealed_sales": dict(sealed),
        "method": (
            "Cash is public priced settlements less fees (1% + 210) and supply payments. Sealed settlements "
            "count by shop only. Price and estimated margin use priced sales; cost is the 24 h weighted supply "
            "average across grades for the shop/SKU, falling back to market/SKU. Public stock is a point-in-time "
            "SKU count across grades. The requested gap is (rival sales − ours) × (estimated rival unit margin "
            "− ours). This product is a comparison statistic, not realized cash or a causal effect."
        ),
    }


def priorities(table):
    """Select distinct products where the rival leads on volume and estimated unit margin."""
    result = {}
    for row in table.get("products", []):
        if row["sales_gap"] > 0 and (row["estimated_unit_margin_gap"] or 0) > 0:
            result.setdefault((row["sku"], row["grade"]), row)
    return list(result.values())[:2]

