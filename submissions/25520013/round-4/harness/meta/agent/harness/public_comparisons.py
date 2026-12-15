"""Per-grade public transaction prices, counts and supply lot costs."""
from collections import Counter, defaultdict
from decimal import Decimal
from statistics import median, quantiles

from item_economics import net_sale
from market_metrics import finite_amount, ours

DAY = 86400
GRADES = ("A", "B", "C")
FILE = "data/market_comparisons.json"


def survey(events, now):
    grade_sales = defaultdict(list)
    totals = Counter()
    own = Counter()
    supply = defaultdict(list)
    for event in events:
        row, kind = event["data"], event["kind"]
        sku = row.get("sku")
        age = now - event["ts"]
        if not sku or not 0 <= age < 3 * DAY:
            continue
        if kind == "settle" and row.get("grade") in GRADES:
            key = sku, row["grade"]
            if age < DAY:
                totals[key] += 1
                own[key] += ours(row)
            price = finite_amount(row)
            if not row.get("sealed") and price is not None and price > 0:
                grade_sales[key].append((age, price))
        if kind == "supply":
            amount, qty = row.get("total"), row.get("qty")
            if age < DAY and type(qty) is int and qty > 0 and type(amount) in (int, float) and amount > 0:
                supply[sku].append((amount / qty, qty))
    table = defaultdict(dict)
    for sku, grade in set(grade_sales) | set(totals):
        samples = grade_sales[sku, grade]
        recent = [price for age, price in samples if age < DAY]
        prices = recent or [price for _, price in samples]
        table[sku][grade] = dict(n=len(prices), hours=24 if recent else 72 if prices else 0,
                                last_public_sale_at=now-min(age for age,_ in samples) if samples else None,
                                public_n_72h=len(samples),
                                median=median(prices) if prices else None,
                                p25=quantiles(prices,n=4,method="inclusive")[0] if len(prices)>1 else
                                prices[0] if prices else None, sales_24h=totals[sku,grade],
                                ours_24h=own[sku,grade])
    costs = {}
    for sku, lots in supply.items():
        ordered = sorted(lots)
        count = sum(qty for _, qty in ordered)
        def at(position):
            for price, qty in ordered:
                if position < qty:
                    return price
                position -= qty
        costs[sku] = dict(median=round((at((count-1)//2) + at(count//2))/2,2), n=count,
                          lots=len(lots), basis="공개 매입 로트 단가 · 등급 합계")
    return dict(as_of=now, prices=dict(table), supply_costs=costs)


def share_rows(comparisons, hydrated, stock, prices, policy, now):
    observed_own = Counter()
    for event in hydrated:
        if event["kind"] == "settle" and now - DAY <= event["ts"] < now and ours(event["data"]):
            row = event["data"]
            observed_own[row.get("sku"), row.get("grade")] += 1
    holdings, listings = Counter(), defaultdict(list)
    for unit in stock:
        key = unit.get("sku"), unit.get("grade")
        holdings[key] += 1
        entry = prices.get(unit.get("unit")) or {}
        if type(entry.get("price")) is int and entry["price"] > 0:
            listings[key].append(entry["price"])
    factors = policy.get("thresholds", policy)
    multiplier = Decimal(str(factors.get("food_floor_multiple", 1.03)))
    addition = Decimal(str(factors.get("food_floor_add", 300)))
    result = []
    for sku, grades in comparisons["prices"].items():
        supply = comparisons["supply_costs"].get(sku, {})
        cost = supply.get("median")
        floor = float(Decimal(str(cost)) * multiplier + addition) if cost is not None else None
        for grade, data in grades.items():
            market_price = data["median"]
            net_margin = net_sale(market_price) - cost if market_price and cost is not None else None
            margin = market_price - floor if floor is not None and market_price and market_price >= floor else None
            if net_margin is not None and net_margin <= 0:
                margin = None
            count, held = data["sales_24h"], holdings[sku, grade]
            result.append(dict(sku=sku, grade=grade, market_price=market_price, price_n=data["n"],
                               hours=data["hours"], market_units=count, own_units=observed_own[sku,grade],
                               held=held, own_price=median(listings[sku,grade]) if listings[sku,grade] else None,
                               cost=cost, cost_n=supply.get("n",0), floor=floor, market_margin=margin, estimated_net_margin=net_margin,
                               cover_full_market_h=round(24 * held / count, 3) if count else None,
                               volume_margin=round(margin*count,2) if margin is not None else None))
    return sorted(result,key=lambda row:(-(row["volume_margin"] or 0),row["sku"],row["grade"]))
