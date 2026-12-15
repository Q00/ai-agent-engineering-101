"""Twenty-four-hour product economics from public events and our unit book."""
from collections import Counter, defaultdict
from math import sqrt
from statistics import median

from market_metrics import HOUR, OURS, finite_amount, ours

DAY = 24 * HOUR


def net_sale(amount):
    return amount * .99 - 210


def cash_summary(events, aliases):
    shops = defaultdict(lambda: dict(revenue=0, supplies=0, unpriced=0, sales=0))
    for kind, _, data in events:
        if kind not in ("settle", "supply") or not data.get("shop"):
            continue
        raw = str(data["shop"]).rstrip("/")
        name = OURS if ours(data) else aliases.get(raw, raw)
        row = shops[name]
        if kind == "supply":
            row["supplies"] += data.get("total") or 0
        else:
            amount = finite_amount(data)
            row["sales"] += 1
            row["unpriced"] += amount is None
            row["revenue"] += amount or 0
    for row in shops.values():
        row["cash"] = None if row["unpriced"] else .99 * row["revenue"] - 210 * row["sales"] - row["supplies"]
        row["score"] = None if row["cash"] is None else .75 * row["cash"] + .25 * row["revenue"]
    return shops


def stockout_hours(moves, closing_ids, start, end, stock_at):
    """Integrate time with zero observed units, anchored to the latest inventory snapshot."""
    if stock_at is None:
        return None
    inventory = set(closing_ids)
    ordered = sorted(moves, key=lambda move: (move[0], not move[2], move[1]))
    for ts, unit, added in reversed(ordered):
        if start <= ts <= stock_at:
            (inventory.discard if added else inventory.add)(unit)
    empty_seconds = 0
    previous = start
    for ts, unit, added in ordered:
        if not start <= ts < end:
            continue
        if not inventory:
            empty_seconds += ts - previous
        (inventory.add if added else inventory.discard)(unit)
        previous = ts
    if not inventory:
        empty_seconds += end - previous
    return empty_seconds / HOUR


def measure(events, end, coverage_start, book, stock, stock_at, aliases, top, *, product_skus=None):
    start = end - DAY
    if coverage_start > start:
        return {}
    event_map = {e["seq"]: e for e in events}
    timeline = [(e["kind"], e["ts"], e["data"]) for e in event_map.values() if e["ts"] < end]
    now = [e for e in timeline if e[1] >= start]
    prior = [e for e in timeline if start - DAY <= e[1] < start]
    # Joins preserve aliases of shops that changed their public endpoint during the window.
    aliases = {**{d["url"].rstrip("/"): d["name"] for kind, _, d in timeline
                  if kind == "join" and d.get("url") and d.get("name")}, **aliases}
    shops = cash_summary(now, aliases)
    previous = cash_summary(prior, aliases).get(OURS) if coverage_start <= start - DAY else None
    own = shops.get(OURS) or dict(revenue=0, cash=0, score=0, sales=0, unpriced=0)
    comparison = [dict(shops[name], shop=name) for name in top if name in shops]
    count = sum(row["sales"] for row in shops.values())
    share = own["sales"] / count if count else None
    own = dict(own, share=share, se=sqrt(share * (1 - share) / count) if count else None)
    balances = sorted((row["ts"], row["balance"]) for row in book
                      if isinstance(row.get("balance"), (int, float)))
    before = next((row for row in reversed(balances) if row[0] <= start), None)
    after = next((row for row in reversed(balances) if row[0] <= end), None)
    if before and after and start - before[0] <= HOUR / 2 and end - after[0] <= HOUR / 2:
        own["book_cash"] = after[1] - before[1]

    units = {}
    closing = defaultdict(set)
    for row in book:
        for key in ("bought", "sold", "expired"):
            units.update({u["unit"]: u for u in row.get(key) or [] if u.get("unit")})
    for unit in stock:
        if unit.get("unit") and unit.get("sku"):
            units[unit["unit"]] = unit
            closing[unit["sku"]].add(unit["unit"])

    demand, own_sales, matched, margin, cash = Counter(), Counter(), Counter(), Counter(), Counter()
    names, prices, costs, moves = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    known_buys, known_removals, incomplete_cash = set(), set(), set()
    for kind, ts, data in now:
        sku = data.get("sku")
        if kind == "settle" and sku:
            demand[sku] += 1
            names.setdefault(sku, data.get("name") or sku)
            amount = finite_amount(data)
            grade = data.get("grade")
            if not ours(data):
                if grade and amount is not None:
                    prices[sku, grade].append(amount)
                continue
            own_sales[sku] += 1
            unit_id = data.get("unit")
            if unit_id:
                known_removals.add(unit_id)
                moves[sku].append((ts, unit_id, False))
            if amount is None:
                incomplete_cash.add(sku)
                continue
            cash[sku] += net_sale(amount)
            cost = units.get(unit_id, {}).get("cost")
            if isinstance(cost, (int, float)):
                margin[sku] += net_sale(amount) - cost
                matched[sku] += 1
        elif kind == "supply" and sku and ours(data):
            cash[sku] -= data.get("total") or 0
            for unit_id in data.get("units") or []:
                known_buys.add(unit_id)
                moves[sku].append((ts, unit_id, True))
                unit = units.get(unit_id, {})
                if unit.get("grade") and isinstance(unit.get("cost"), (int, float)):
                    costs[sku, unit["grade"]].append(unit["cost"])
        elif kind == "expire" and ours(data):
            for unit_id, sku in zip(data.get("units") or [], data.get("skus") or []):
                known_removals.add(unit_id)
                moves[sku].append((ts, unit_id, False))

    # The book also identifies unmatched removals and supplies missed by the ledger.
    for row in book:
        for unit in row.get("bought") or []:
            unit_id, sku = unit.get("unit"), unit.get("sku")
            ts = unit.get("supplied_at") or row["ts"]
            if unit_id and sku and start <= ts < end and unit_id not in known_buys:
                moves[sku].append((ts, unit_id, True))
                known_buys.add(unit_id)
                incomplete_cash.add(sku)
                if unit.get("grade") and isinstance(unit.get("cost"), (int, float)):
                    costs[sku, unit["grade"]].append(unit["cost"])
        for unit in row.get("sold") or []:
            unit_id, sku = unit.get("unit"), unit.get("sku")
            if unit_id and sku and start <= row["ts"] < end and unit_id not in known_removals:
                moves[sku].append((row["ts"], unit_id, False))
                known_removals.add(unit_id)
                incomplete_cash.add(sku)

    def grades(values, sku):
        return {grade: {"median": median(xs), "n": len(xs)}
                for (item, grade), xs in sorted(values.items()) if item == sku}

    stock_at = stock_at if stock_at and start <= stock_at <= end and end - stock_at <= HOUR else None
    products = []
    selected = (sorted(demand, key=lambda sku: (-demand[sku], sku))[:15]
                if product_skus is None else sorted(product_skus))
    for sku in selected:
        count = demand[sku]
        share = own_sales[sku] / count if count else None
        products.append(dict(
            sku=sku, name=names.get(sku, sku), demand=count, own_sales=own_sales[sku],
            share=share, se=sqrt(share * (1 - share) / count) if count else None,
            competitor_prices=grades(prices, sku), unit_costs=grades(costs, sku),
            margin=margin[sku] if matched[sku] else None, matched=matched[sku],
            stockout_h=stockout_hours(moves[sku], closing[sku], start, end, stock_at),
            cash_per_h=None if sku in incomplete_cash else cash[sku] / 24,
        ))
    return dict(start=start, end=end, own=own, previous=previous, top=comparison, products=products)
