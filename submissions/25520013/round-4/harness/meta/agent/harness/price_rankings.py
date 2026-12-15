"""Rank prices from timed listing episodes and our receipts, without applying them."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING
import re

from harness import next_tools
from item_economics import net_sale
from market_metrics import finite_amount, ours

DAY=86400
HOUR=3600
EVENT=re.compile(r"OK\n(G[0-9a-fA-F]{8}) ([ABC]) \d+개 가격 ([\d,]+)~([\d,]+)")


def exposures(steps, events, book, stock, begin, end):
    starts=defaultdict(list)
    for step in steps:
        stamp=step.get("ts",0)
        if not begin-DAY<=stamp<end or step.get("action")!="price":
            continue
        match=EVENT.match(next_tools.result_text(step))
        if match:
            sku,grade,*values=match.groups()
            minimum,maximum=map(lambda value:int(value.replace(",","")),values)
            starts[sku,grade].append((stamp,minimum if minimum==maximum else None))
    cost={}
    for snapshot in book:
        for kind in ("bought","sold","expired"):
            for item in snapshot.get(kind,()):
                if isinstance(item.get("cost"),(int,float)):
                    cost[item.get("unit")]=item["cost"]
    cost.update({item["unit"]:item["cost"] for item in stock
                 if item.get("unit") and isinstance(item.get("cost"),(int,float))})
    sales=defaultdict(list)
    for row in events:
        ts,data=row["ts"],row["data"]
        if row["kind"]=="settle" and begin<=ts<end and ours(data):
            sales[data.get("sku"),data.get("grade")].append((ts,finite_amount(data),cost.get(data.get("unit"))))
    values={}
    for group,timeline in starts.items():
        timeline.sort()
        seconds, counts, gross, profit, missing_amount, missing_cost=(Counter() for _ in range(6))
        for (ts,price),(change,_) in zip(timeline,[*timeline[1:],(end,None)]):
            start=max(begin,ts)
            if price is None or start>=change:
                continue
            seconds[price]+=change-start
            for at,paid,unit_cost in sales[group]:
                if not start<=at<change:
                    continue
                counts[price]+=1
                if paid is None:
                    missing_amount[price]+=1
                    continue
                gross[price]+=paid
                if unit_cost is None:
                    missing_cost[price]+=1
                    continue
                profit[price]+=net_sale(paid)-unit_cost
        by_price={}
        for price,duration in seconds.items():
            hours=duration/HOUR
            known=counts[price]-missing_amount[price]-missing_cost[price]
            by_price[price]=dict(price=price,hours=hours,n=counts[price],units_per_hour=counts[price]/hours,
                                 revenue_per_hour=round(gross[price]/hours,2) if not missing_amount[price] else None,
                                 profit_per_hour=round(profit[price]/hours,2) if known or counts[price]==0 else None,
                                 profit_known_n=known)
        values[group]=by_price
    return values


def ceil_ten(value):
    return int((Decimal(str(value))/10).to_integral_value(rounding=ROUND_CEILING))*10


def options(grade, measured):
    floor=grade.get("floor")
    if floor is None:
        return []
    current, median_value = grade.get("own"), grade.get("median")
    median_price=max(floor,ceil_ten(median_value)) if median_value is not None else None
    current_price=ceil_ten(current) if current is not None else None
    preferred=grade.get("proposal")
    by_price={}
    for price in set(measured) | {current_price,median_price,preferred}:
        if price is None:
            continue
        if price<floor and price!=current_price:
            continue
        evidence=measured.get(price) or dict(price=price,hours=0,n=0,units_per_hour=None,
                                             revenue_per_hour=None,profit_per_hour=None)
        tags=[tag for value,tag in ((current_price,"현재"),(median_price,"중앙값")) if price==value]
        if price==preferred and grade.get("purpose")=="처분":
            tags.append("처분")
        by_price[price]=dict(evidence,tags=tags,available=price>=floor)
    def key(row):
        return (not row["available"],row["revenue_per_hour"] is None,-(row["revenue_per_hour"] or 0),
                row["price"]!=preferred,-row["n"],-row["price"])

    ranked=sorted((r for r in by_price.values() if r["available"]),key=key)
    best=ranked[:1]
    for required in (current_price,median_price):
        if required in by_price and by_price[required] not in best:
            best.append(by_price[required])
    for row in ranked:
        if len(best)>=3:
            break
        if row not in best:
            best.append(row)
    return [dict(row,rank=i+1) for i,row in enumerate(sorted(best,key=key))]


def attach(flow, steps, events, book, stock, now):
    if not flow.get("covered"):
        return
    counts=exposures(steps,events,book,stock,now-DAY,now)
    value = Counter()
    for unit in stock:
        if isinstance(unit.get("cost"),(int,float)):
            value[unit.get("sku"),unit.get("grade")]+=unit["cost"]
    for sku,row in flow["held"].items():
        for grade in row["grades"]:
            key=sku,grade["grade"]
            grade["stock_value"]=value[key]
            grade["price_options"]=options(grade,counts.get(key,{}))
