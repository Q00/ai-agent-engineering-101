"""Verify observed competitor prices and wholesale charges for sale selection."""

from collections import defaultdict
from hashlib import sha256
import json
from statistics import median_low

from .store import json_text


PRICE_LOOKBACK = 86_400
LEDGER_PAGE = 500


def update_trade_evidence(fetch, cache, *, own_shop, now, page_budget=40):
    """Catch up from one public cursor, retaining only sale comparables and our supply receipts."""
    head = fetch("/api/ledger?after=-1")
    if (not isinstance(head, list) or not head or not isinstance(head[-1], dict)
            or type(head[-1].get("seq")) is not int or head[-1]["seq"] < 1):
        raise ValueError("missing ledger cursor")
    end = head[-1]["seq"]
    if not isinstance(cache, dict) or cache.get("shop") != own_shop or type(cache.get("cursor")) is not int \
            or not 0 <= cache["cursor"] <= end:
        cache = {}
    cursor = cache.get("cursor", 0)
    sales = [row for row in cache.get("sales", ()) if row["ts"] >= now - PRICE_LOOKBACK]
    supply = list(cache.get("supply", ()))
    for _ in range(page_budget):
        if cursor == end:
            return {"shop": own_shop, "cursor": cursor, "sales": sales, "supply": supply}
        page = fetch(f"/api/ledger?after={cursor}")
        if not isinstance(page, list) or not page or len(page) > LEDGER_PAGE:
            raise ValueError("missing ledger page")
        for row in page:
            if not isinstance(row, dict) or row.get("seq") != cursor + 1:
                raise ValueError("missing or repeated ledger entry")
            cursor += 1
            data = row.get("data")
            if row.get("round") == 4 and isinstance(data, dict):
                if row.get("kind") == "settle" and not data.get("sealed") and now - PRICE_LOOKBACK <= row["ts"]:
                    fields = ("shop", "sku", "item", "grade", "amount")
                    sales.append({**{key: row[key] for key in ("round", "seq", "kind", "ts")},
                                  "data": {key: data[key] for key in fields if key in data}})
                if row.get("kind") == "supply" and data.get("shop") == own_shop:
                    fields = ("shop", "sku", "qty", "units", "total", "storage", "fees")
                    supply.append({**{key: row[key] for key in ("round", "seq", "kind", "ts")},
                                   "data": {key: data[key] for key in fields if key in data}})
            if cursor == end:
                break
    if cursor == end:
        return {"shop": own_shop, "cursor": cursor, "sales": sales, "supply": supply}
    raise ValueError("ledger catch-up exceeded its page budget")


def comparable_prices(ledger, shops, own_shop, now, sku):
    """Use only exact-SKU confirmed prices, grouped by grade and distinct shop."""
    if isinstance(shops, dict):
        shops = shops.get("shops")
    if not isinstance(ledger, list) or not isinstance(shops, list):
        return {}
    aliases = {}
    for row in shops:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str) or not row["name"]:
            continue
        name, url = row["name"], row.get("url")
        aliases[name] = name
        if isinstance(url, str) and url.startswith("https://"):
            aliases[url.rstrip("/")] = name
    grades = defaultdict(list)
    seen = set()
    for event in ledger:
        if not isinstance(event, dict) or event.get("round") != 4 or event.get("kind") != "settle":
            continue
        data, seq, stamp = (event.get(key) for key in ("data", "seq", "ts"))
        if (not isinstance(data, dict) or data.get("sealed") or type(seq) is not int or seq <= 0
                or seq in seen or type(stamp) not in (int, float) or not now - PRICE_LOOKBACK <= stamp <= now):
            continue
        amount, grade, url = data.get("amount"), data.get("grade"), data.get("shop")
        seller = aliases.get(url.rstrip("/")) if isinstance(url, str) else None
        if (data.get("sku", data.get("item")) != sku or grade not in ("A", "B", "C") or not seller
                or seller == own_shop or type(amount) is not int or amount <= 0):
            continue
        seen.add(seq)
        grades[grade].append((amount, seller, seq))
    return {grade: {"grade": grade, "lowest": min(row[0] for row in rows),
                    "median": median_low(row[0] for row in rows), "sample": len(rows),
                    "sellers": len({row[1] for row in rows}), "refs": sorted(row[2] for row in rows)}
            for grade, rows in grades.items() if len(rows) >= 3 and len({row[1] for row in rows}) >= 2}


RETAIL_SNAPSHOT_SECONDS = 1800


def profitable_price(market, cost, low, high):
    """Find the least price in the range that covers verified costs and fees."""
    if not 0 < low <= high or market.net_sale(high) <= cost:
        return None
    while low < high:
        middle = (low + high) // 2
        if market.net_sale(middle) > cost:
            high = middle
        else:
            low = middle + 1
    return low


def market_retail_prices(market, rows, evidence, now):
    """Start 5% below the recent median and retain a positive margin after fees."""
    by_sku = defaultdict(list)
    for row in rows:
        if (isinstance(row, dict) and isinstance(row.get("sku"), str)
                and isinstance(row.get("unit"), str) and type(row.get("list_price")) is int):
            by_sku[row["sku"]].append(row)
    prices = {}
    for sku, units in by_sku.items():
        benchmarks = evidence["benchmarks"].get(sku, {})
        costs = verified_unit_costs(evidence["supply"], units, shop=evidence["shop"], sku=sku, now=now)
        for unit in units:
            ident, grade = unit["unit"], unit.get("grade")
            median = benchmarks.get(grade)
            if ident not in costs or median is None:
                continue
            cost = costs[ident]
            ceiling = min(unit["list_price"] - 1, median)
            price = profitable_price(market, cost, max(1, min(ceiling, median * 95 // 100)), ceiling)
            prices[ident] = {"sku": sku, "grade": grade, "price": price, "cost": cost,
                             "at_market_ceiling": ceiling}
    return prices


def refresh_retail_prices(store, market, *, rows, sales, shops, supply, own_shop, now):
    """Record ordinary sale prices for units with paid cost and comparable demand."""
    by_sku = defaultdict(list)
    for row in rows:
        by_sku[row["sku"]].append(row)
    result = {}
    for sku, units in by_sku.items():
        comparisons = comparable_prices(sales, shops, own_shop, now, sku)
        costs = verified_unit_costs(supply, units, shop=own_shop, sku=sku, now=now)
        for unit in units:
            ident = unit.get("unit")
            basis = comparisons.get(unit.get("grade"))
            if not isinstance(ident, str) or ident not in costs or basis is None:
                continue
            retail = min(unit["list_price"] - 1, basis["median"])
            if retail <= 0 or market.net_sale(retail) <= costs[ident]:
                continue
            # Start below the observed low wherever feasible. Limit an increase to the median.
            low = max(1, min(retail, basis["lowest"] - 1))
            high = retail
            while low < high:
                mid = (low + high) // 2
                if market.net_sale(mid) > costs[ident]:
                    high = mid
                else:
                    low = mid + 1
            result[ident] = {"sku": sku, "grade": unit["grade"], "price": low, "cost": costs[ident]}
    ref = f"{now}:{sha256(json_text(result).encode('utf-8')).hexdigest()[:16]}"
    store.observe(market.epoch, "retail_prices", ref, now, now, result)


def current_retail_prices(store, epoch, now, *, market=None, rows=()):
    with store.connection() as db:
        row = db.execute(
            """SELECT body FROM observation WHERE epoch=? AND source='retail_prices'
               AND recorded_at BETWEEN ? AND ? ORDER BY recorded_at DESC, rowid DESC LIMIT 1""",
            (epoch, now - RETAIL_SNAPSHOT_SECONDS, now),
        ).fetchone()
        evidence = db.execute(
            """SELECT body, recorded_at FROM observation WHERE epoch=? AND source='public_retail_evidence'
               AND recorded_at <= ? ORDER BY recorded_at DESC, rowid DESC LIMIT 1""",
            (epoch, now),
        ).fetchone() if market is not None else None
    prices = json.loads(row[0]) if row else {}
    if evidence:
        computed = market_retail_prices(market, rows, json.loads(evidence[0]), now)
        if now - evidence[1] > RETAIL_SNAPSHOT_SECONDS:
            computed = {unit: dict(terms, price=None, at_market_ceiling=None)
                        for unit, terms in computed.items() if unit not in prices}
        prices.update(computed)
    return prices


def verified_unit_costs(ledger, inventory, *, shop, sku, now, extra_per_unit=0):
    """Add each unit's share of the official supply storage and forum charges."""
    if (not isinstance(ledger, list) or not isinstance(inventory, list) or type(extra_per_unit) is not int
            or extra_per_unit < 0):
        return {}
    stock = {row["unit"]: row["cost"] for row in inventory
             if isinstance(row, dict) and row.get("sku") == sku and isinstance(row.get("unit"), str)
             and type(row.get("cost")) is int and row["cost"] > 0}
    costs = {}
    conflicting = set()
    for event in ledger:
        if not isinstance(event, dict) or event.get("round") != 4 or event.get("kind") != "supply":
            continue
        data, stamp = event.get("data"), event.get("ts")
        if (not isinstance(data, dict) or data.get("shop") != shop or data.get("sku") != sku
                or type(stamp) not in (int, float) or not 0 <= stamp <= now):
            continue
        units, quantity = data.get("units"), data.get("qty")
        charges = (data.get("total"), data.get("storage"), data.get("fees"))
        if (not isinstance(units, list) or type(quantity) is not int or quantity <= 0 or len(units) != quantity
                or any(not isinstance(unit, str) for unit in units) or len(set(units)) != quantity
                or any(type(value) is not int or value < 0 for value in charges)):
            continue
        goods, storage, fees = charges
        if all(unit in stock for unit in units) and sum(stock[unit] for unit in units) != goods:
            continue
        extra = (storage + fees + quantity - 1) // quantity + extra_per_unit
        for unit in stock.keys() & set(units):
            value = stock[unit] + extra
            if unit in costs and costs[unit] != value:
                conflicting.add(unit)
            costs[unit] = value
    return {unit: cost for unit, cost in costs.items() if unit not in conflicting}
