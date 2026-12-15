"""Trading observations derived from listed stock and public settlement records."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING
from statistics import median
import re

from harness import missed_demand, next_tools
from market_metrics import finite_amount, ours

HOUR = 3600
DAY = 24 * HOUR


def ceil_ten(value):
    return int((Decimal(str(value)) / 10).to_integral_value(rounding=ROUND_CEILING)) * 10


def goods_path(unit, now, limits):
    cert = (unit.get("cert") or {}).get("cert") or {}
    supplied = cert.get("supplied_at") or unit.get("supplied_at") or unit.get("received_at")
    if not supplied:
        return None
    age = (now - supplied) / DAY
    start = limits.get("goods_clear_after_days", 2)
    if age < start:
        return None
    long_days = limits.get("goods_clear_long_days", 7)
    minimum = limits.get("goods_clear_long_min_fraction", .10) if age > long_days else limits.get("goods_clear_min_fraction", .40)
    drop = limits.get("goods_clear_daily_drop", .12)
    fraction = max(minimum, 1 - drop * (age - start))
    credits = ceil_ten(round(unit["cost"] * fraction, 6))
    return dict(age=age, long=age > long_days, rate=drop, fraction=fraction,
                credits=credits, cost=unit["cost"], storage=unit["cost"] * .005)


def desk_floor_counts(own_sales, book, buyer_book, events, discount, now):
    history, _ = missed_demand.purchase_history(buyer_book, events, now)
    bought_cost = {}
    for snapshot in book:
        for kind in ("bought", "sold", "expired"):
            for unit in snapshot.get(kind, ()):
                if unit.get("unit") and isinstance(unit.get("cost"), (int, float)):
                    bought_cost[unit["unit"]] = unit["cost"]
    sales = exact = rounded = missing = 0
    for stamp, row in own_sales:
        if sum(stamp - 7*DAY <= prior < stamp for prior, _ in history.get(row.get("buyer"), ())) < 2:
            continue
        sales += 1
        cost, paid = bought_cost.get(row.get("unit")), finite_amount(row)
        if cost is None or paid is None:
            missing += 1
            continue
        minimum = ceil_ten(Decimal(str(cost)) * Decimal("1.03") + 300)
        if discount > 0 and paid < minimum:
            exact += 1
        elif discount > 0 and paid == minimum:
            rounded += 1
    return dict(setting=discount, regular_sales=sales, floor_no_discount=exact,
                at_floor_unresolved=rounded, missing=missing)


def rice_price_performance(steps, events, begin, end):
    starts = []
    for step in steps:
        stamp = step.get("ts", 0)
        args = step.get("args") or {}
        if not begin - DAY <= stamp < end or step.get("action") != "price" or args.get("grade") != "B":
            continue
        match = re.match(r"OK\nG08f8a849 B \d+개 가격 ([\d,]+)~([\d,]+)", next_tools.result_text(step))
        if match:
            lower, upper = (int(part.replace(",","")) for part in match.groups())
            starts.append((stamp,lower if lower==upper else None))
    if not starts:
        return []
    sales = [(row["ts"],finite_amount(row["data"])) for row in events
             if row["kind"]=="settle" and begin<=row["ts"]<end and ours(row["data"])
             and row["data"].get("sku")=="G08f8a849" and row["data"].get("grade")=="B"]
    starts.sort()
    duration = defaultdict(float)
    counted, receipts, missing = Counter(), Counter(), Counter()
    for (stamp,value),(change,_) in zip(starts,[*starts[1:],(end,None)]):
        start = max(stamp,begin)
        if start>=change or value is None:
            continue
        duration[value] += change-start
        for at,amount in sales:
            if start<=at<change:
                counted[value]+=1
                if amount is None:
                    missing[value]+=1
                else:
                    receipts[value]+=amount
    result=[]
    for price,seconds in sorted(duration.items(),reverse=True):
        hours = seconds / HOUR
        result.append(dict(price=price,hours=hours,units=counted[price],revenue=receipts[price],missing=missing[price],
                           units_per_hour=counted[price]/hours,
                           revenue_per_hour=receipts[price]/hours if not missing[price] else None))
    return result


def sale_candidate(grade, held, sold, floor, middle, low, grade_dropped, covered):
    if not covered or floor is None:
        return None, None
    days = held / sold if sold else None
    clearing = grade == "C" or grade_dropped == held or days is None
    if clearing:
        target = ceil_ten(low) - 10 if low else floor
        return max(floor, target), "처분"
    if middle:
        return max(floor, ceil_ten(middle)), "중앙값"
    return None, None


def build(events, book, units, prices, comparisons, policy, desk, buyer_book, now, *, covered):
    limits = policy.get("thresholds", policy)
    bought, sold, sales_grade = Counter(), Counter(), Counter()
    competitors = defaultdict(list)
    own_sales = []
    for event in events:
        stamp, row = event["ts"], event["data"]
        sku, grade = row.get("sku"), row.get("grade")
        if not now - DAY <= stamp <= now or not sku:
            continue
        if event["kind"] == "supply" and ours(row):
            bought[sku] += row.get("qty") or 0
        if event["kind"] != "settle":
            continue
        if ours(row):
            sold[sku] += 1
            sales_grade[sku, grade] += 1
            own_sales.append((stamp,row))
        elif grade in ("A", "B", "C"):
            amount = finite_amount(row)
            if amount and not row.get("sealed"):
                competitors[sku,grade].append(amount)
    price_stats = {sku: {} for sku, _ in competitors}
    for (sku,grade), values in competitors.items():
        price_stats[sku][grade] = dict(low=min(values), n=len(values))
    for sku, grades in comparisons["prices"].items():
        for grade, values in grades.items():
            info = price_stats.setdefault(sku,{}).setdefault(grade,{})
            if values.get("hours") == 24:
                info.update(p25=values.get("p25"), median=values.get("median"), market_n=values.get("n",0))
    initial_grade = {}
    for snapshot in reversed(book):
        for unit in snapshot.get("bought", ()):
            if unit.get("unit") and unit.get("grade") in ("A","B","C"):
                initial_grade.setdefault(unit["unit"],unit["grade"])
    stock = defaultdict(lambda: defaultdict(list))
    for unit in units:
        if unit.get("sku") and unit.get("unit") and unit.get("grade") in ("A","B","C"):
            stock[unit["sku"]][unit["grade"]].append(unit)

    held_rows = {}
    old_goods = []
    for sku, groups in stock.items():
        by_grade = []
        total = sum(map(len, groups.values()))
        for grade, group in sorted(groups.items()):
            listings, floors = [], []
            for unit in group:
                entry = prices.get(unit["unit"]) or {}
                ask, cost = entry.get("price"), unit.get("cost")
                if isinstance(ask, (int,float)) and ask > 0:
                    listings.append(ask)
                if not isinstance(cost, (int,float)):
                    continue
                if unit.get("kind") == "goods":
                    path = goods_path(unit,now,limits)
                    floor = path["credits"] if path else ceil_ten((Decimal(str(cost))+210)/Decimal(".99"))
                    if path and path["long"]:
                        old_goods.append(dict(path,sku=sku,grade=grade,own=ask))
                else:
                    floor=ceil_ten(Decimal(str(cost))*Decimal(str(limits.get("food_floor_multiple",1.03)))
                                   + limits.get("food_floor_add",300))
                floors.append(floor)
            floor = max(floors) if len(floors)==len(group) else None
            basis = price_stats.get(sku,{}).get(grade,{})
            own = median(listings) if listings else None
            middle, low = basis.get("median"), basis.get("low")
            dropped = sum(initial_grade.get(unit["unit"],grade) < grade for unit in group)
            volume = sales_grade[sku,grade]
            proposal, purpose = sale_candidate(grade,len(group),volume,floor,middle,low,dropped,covered)
            by_grade.append(dict(grade=grade,n=len(group),priced=len(listings),own=own,median=middle,low=low,
                                 low_n=basis.get("n",0), floor=floor, room=low-floor if low and floor is not None else None,
                                 proposal=proposal, purpose=purpose, grade_dropped=dropped,
                                 cheaper=ceil_ten(low)-10 >= floor if low and floor is not None else None,
                                 sold=volume,
                                 days=round(len(group)/sales_grade[sku,grade],2) if covered and sales_grade[sku,grade] else None,
                                 marked=bool(covered and not sales_grade[sku,grade] and own is not None and middle and own>middle)))
        held_rows[sku] = dict(sku=sku,held=total,bought=bought[sku],sold=sold[sku],
                              days=round(total/sold[sku],2) if covered and sold[sku] else None, grades=by_grade)
    discount = desk.get("regular_discount", .03)
    if not isinstance(discount,(int,float)) or not 0 <= discount <= .10:
        discount = .03
    regular = desk_floor_counts(own_sales,book,buyer_book,events,discount,now) if covered else dict(setting=discount)
    return dict(held=held_rows, comparisons=price_stats, covered=covered, bought=sum(bought.values()),sold=sum(sold.values()),
                old_goods=sorted(old_goods,key=lambda row:(-row["storage"],row["sku"])), regular=regular)
