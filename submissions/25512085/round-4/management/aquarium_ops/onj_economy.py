"""Compute rolling product evidence for Shop. No dispatch, price writes or identifiers."""
import collections
import functools
import hashlib
import json
import math
import statistics
from onj_network import GUIDE


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",",":")).encode()).hexdigest()


@functools.lru_cache(maxsize=2)
def catalog(path, stamp):
    return {p["sku"]:p for p in read(path)}


def history(events, costs, talk, checkout, now):
    h = collections.defaultdict(lambda:dict(sold=0,expired=0,loss=0,margin=0,
                                            views=0,wins=0,missing=0,last=0,cost_sum=0))
    paid = set()
    for r in events:
        if not now-86400 <= r["ts"] <= now:
            continue
        if r["kind"]=="expire":
            items=r.get("skus") or []
            for sku in items:
                h[sku]["expired"]+=1
                # Exact for individual lots. Multiple-SKU events share the batch loss.
                h[sku]["loss"]+=r["cost"]/len(items)
        if r["kind"]!="settle" or not r.get("sku"):
            continue
        v=h[r["sku"]]
        v["sold"]+=1
        v["last"]=max(v["last"],r["ts"])
        cost=costs.get(r.get("unit"),{}).get("cost")
        if all(type(i) is int for i in (cost,r.get("amount"),r.get("shop_fee"))):
            v["cost_sum"]+=cost
            v["margin"]+=r["amount"]-r["shop_fee"]-cost
        else:
            v["missing"]+=1
        if r.get("checkout_hash"):
            paid.add(r["checkout_hash"])
    seen=set()
    for r in talk:
        token=checkout(r)
        sku=(r.get("checkout") or {}).get("sku")
        if sku and token and token not in seen and now-86400<=r["ts"]<=now-240:
            seen.add(token)
            h[sku]["views"]+=1
            h[sku]["wins"]+=int(token in paid)
    return h


def unit_economics(kind, cost, margin, hours, sold, expired, loss, forecast, *,
                   held=0, network=GUIDE, sold_cost=None, review=None):
    """Price the next unit at replacement cost. All ceilings precede the transfer fee."""
    if not cost or cost<=0 or margin is None or kind not in ("food","goods"):
        return None
    # A more expensive replacement consumes historical margin. Do not assume a
    # windfall when wholesale prices fall, since the selling price can follow.
    repricing = max(0, cost-sold_cost) if sold_cost is not None else 0
    adjusted = margin-repricing
    horizon = max(6,min(48,24*(held+1)/max(1,sold))) if kind=="goods" else 0
    carry = math.ceil(cost*.005*horizon)
    # The guide already deducts six hours of carry. Compare like margins before
    # applying the holding horizon, observed expiry and one marginal transfer.
    if type(forecast) in (float,int) and math.isfinite(forecast):
        adjusted = min(adjusted, forecast + (math.ceil(cost*.005*6) if kind=="goods" else 0))
    if kind=="food" and expired:
        # Observed disposal loss per resolved unit, not a forecast of certain expiry.
        spoilage = (loss or cost*expired)/max(1,sold+expired)
    elif kind=="food" and hours and hours<=48 and not sold:
        spoilage = cost*.05
    else:
        spoilage=0
    expected = adjusted*(sold/(sold+expired) if expired else 1)
    before_transfer = expected-spoilage-carry
    # The independent demand review already includes its own carry/expiry.
    # Use it only as a ceiling, never as an additional cost.
    if type(review) in (int,float) and math.isfinite(review):
        before_transfer = min(before_transfer,review)
    return dict(margin=round(margin,2), replacement=round(repricing,2),
                expected_margin=round(expected,2), carry=carry, hours=round(horizon,1),
                spoilage=round(spoilage,2), network=network,
                review_discount=round(max(0,expected-spoilage-carry-before_transfer),2),
                profit=math.floor(before_transfer-network))


def estimate(kind, cost, margin, hours, sold, expired, loss, forecast, *, demand=0, held=0, network=GUIDE):
    result=unit_economics(kind,cost,margin,hours,sold,expired,loss,forecast,held=held,network=network)
    return result["profit"] if result else None


def decide(base, kind, have, score, evidence, demand):
    """Return ceilings, never add a product or raise an owner target."""
    sold,expired=evidence["sold"],evidence["expired"]
    if score is None or evidence["missing"]:
        return 0,"원가 미확인"
    if score<=0:
        return 0,"보관·폐기·송금 반영 후 이익 없음"
    if kind=="goods" and have and sold<=have:
        return 1,"비식품 보유량 우선 소진"
    if evidence["views"]>=3 and not evidence["wins"]:
        return 1,"결제 미전환 반복"
    if expired:
        return 1,"폐기 이력"
    if sold<2 and demand<3:
        return 1,"판매량 확인 중"
    return min(base,max(1,math.ceil(sold/2),2 if demand>=3 else 1)),"판매·수요 반영"


def clearance(stock, history, market, policy, now):
    """Rank existing, saleable C goods. Compute a review price, not a new checkout amount."""
    charges={r["sku"]:r["hourly"] for r in stock.get("goods_carry",[])}
    totals=collections.Counter()
    for r in stock["rows"]:
        totals[r["sku"]]+=r["quantity"]
    result=[]
    for r in stock["rows"]:
        sku=r["sku"]
        if (r["kind"]!="goods" or r["grade"]!="C" or r["available_quantity"]<1 or
                sku not in policy.get("goods_clearance_prices",{}) or not r.get("sell_price")):
            continue
        price=r["sell_price"]
        rate=round(charges.get(sku,0)/max(1,totals[sku]))
        if rate<=0:
            continue
        same=[v["price"] for v in market if v.get("sku")==sku and v.get("grade")=="C"
              and now-86400<=v["ts"]<=now and type(v.get("price")) is int and v["price"]>0]
        signals=history[sku]
        # No buyer evidence is not a probability. Use a bounded six-hour scenario.
        wait=min(24,max(1,round(24/signals["sold"]))) if signals["sold"] else 6
        discount=min(math.floor(rate*wait/.99),int(price*.10))
        floor=max(1000,price-discount)
        candidate=max(floor,min(price,round(statistics.median(same)))) if same else floor
        result.append(dict(sku=sku,name=r["name"][:42],price=price,hourly=rate,
                           wait_h=wait,forecast_cost=rate*wait,review_price=candidate,
                           break_even_h=round((price-candidate)*.99/rate,1),sold=signals["sold"],
                           market_sales=len(same),quotes=signals["views"]))
    return sorted(result,key=lambda r:-r["hourly"])


def make_plan(root,events,now,info,talk,checkout):
    ctrl=root/"app/market-control"
    stock=read(ctrl/"shop_catalog.json")
    policy=read(root/"policy.json")
    owner=read(root/"restock_owner_orders.json")
    review=read(root/"market_input/restock_demand_review.json")
    pred=read(ctrl/"predicted_demand.json")
    avg=read(ctrl/"moving_avg_costs.json")
    cache=read(root/"app/customer-flow/ledger_settle_cache.json")
    source=root/"data/catalog-map/catalog_map.json"
    items=catalog(source,source.stat().st_mtime_ns)
    h=history(events,read(root/"market_input/telemetry_unit_costs.json"),talk,checkout,now)
    market=cache["settles"]
    sku_counts=collections.Counter()
    for r in stock["rows"]:
        sku_counts[r["sku"]]+=r["quantity"]
    predictions={x["sku"]:x for key in ("top_goods_candidates","top_food_candidates") for x in pred.get(key,[])} if 0<=now-pred["updated_at"]<=600 else {}
    recent=avg["costs"] if 0<=now-avg["updated_at"]<min(86400,avg.get("ttl_seconds",86400)) else {}
    bought=collections.defaultdict(list)
    for e in events:
        if e["kind"]=="supply" and e.get("qty",0)>0 and e.get("total",0)>0:
            bought[e["sku"]].append(e["total"]/e["qty"])
    plans=[]
    pinned={x["sku"]:x["qty"] for x in owner["orders"] if x.get("pinned") is True and x.get("source")=="owner"}
    automatic={r["sku"]:r for r in review["recommendations"] if r["sku"] not in pinned and 0<=now-review["updated_at"]<=300}
    targets={**pinned,**{s:r["qty"] for s,r in automatic.items()}}
    shortage=info.get("period_net") is not None and info["period_net"]<0
    network=info.get("network_next",GUIDE)
    for sku,base in targets.items():
        product=items.get(sku,{})
        auto=automatic.get(sku,{})
        v=h[sku]
        kind=product.get("kind")
        count=sku_counts[sku]
        p=predictions.get(sku,{})
        costmap=recent.get(sku,{})
        cost=(statistics.median(bought[sku]) if bought[sku] else None) or (
            v["cost_sum"]/v["sold"] if v["sold"] and not v["missing"] else None) or (
            costmap.get("all") or costmap.get("A") or product.get("latest_observed_supply_unit_credits"))
        price=product.get("list_price") or 0
        demand=max(p.get("live_in_town_buyers",0),auto.get("inquiry_buyers",0)-auto.get("refused_buyers",0))
        margin=auto.get("est_net_margin")
        if v["sold"] and not v["missing"]:
            margin=v["margin"]/v["sold"]
        elif margin is None and cost and price:
            if kind=="goods":
                projected=min(price,round(price*policy.get("goods_b_list_pct",55)/100))
            else:
                projected=min(price,math.ceil((cost+210)/.99*(1+policy.get("b_margin_pct",10)/100)))
            margin=projected-projected//100-210-cost
        economics=unit_economics(kind,cost,margin,product.get("shelf_hours"),v["sold"],v["expired"],
                    v["loss"],p.get("expected_unit_profit_6h"),held=count,network=network,
                    sold_cost=v["cost_sum"]/v["sold"] if v["sold"] and not v["missing"] else None,
                    review=auto.get("risk_adjusted_margin")) if not v["missing"] else None
        score=economics["profit"] if economics else None
        target,reason=decide(base,kind,count,score,v,demand)
        if shortage and not v["sold"] and target>1:
            target,reason=1,"적자 중 시험 수량 제한"
        if kind=="goods" and ((cost or 0)>=100000 or sku in policy.get("goods_clearance_prices",{})):
            target,reason=0,"청산·고가 비식품"
        plans.append(dict(sku=sku,name=str(product.get("name",sku))[:30],kind=kind,held=count,
                          source="auto" if auto else "owner",base=base,cap=min(base,target),reason=reason,
                          sold=v["sold"],expired=v["expired"],views=v["views"],wins=v["wins"],
                          profit=score,economics=economics))
    # During a loss, retain the most profitable new lines with actual demand.
    # Existing owner's pinned maximums and the v5 gate are always authoritative.
    if shortage:
        candidates=sorted([r for r in plans if r["source"]=="auto" and r["cap"]],key=lambda x:-x["profit"])
        for i,row in enumerate(candidates):
            if i>=2:
                row.update(cap=0,reason="적자 중 신규 품목 한도")
            else:
                row.update(cap=1,reason="적자 중 소량 시험")
    return dict(version=2,generated_at=now,active=bool(info["stock_current"] and policy.get("allow_restock") is True
                 and 0<=now-info["ledger_at"]<600 and info.get("pending")==0),
                owner=fingerprint(owner),policy=fingerprint(policy),limited=shortage,
                clearance=clearance(stock,h,market,policy,now),targets=plans)
