"""Observed no-stock requests and receipt outcomes, without buyer-facing actions."""
from collections import defaultdict
from decimal import Decimal
import re
from pathlib import Path

from item_economics import net_sale
from market_metrics import finite_amount, ours

HOUR=3600
DAY=24*HOUR
TOKEN_HASH=re.compile(r"[A-Za-z0-9_-]{43}")
STOCKOUT=re.compile(r"조건에 맞는 재고가 없습니다|이전 상품은 품절입니다")
REQUESTS=(
 ("필립스 LED 12W",r"필립스.{0,18}12[ ]*W",r"(?=.*필립스)(?=.*LED)(?=.*(?<![0-9])12[ ]*W)"),
 ("AA·AAA 건전지/충전기",r"(?:AA|AAA|건전지).{0,14}(?:건전지|충전기)",r"(?=.*(?:AA|AAA|에이에이))(?=.*(?:건전지|충전))"),
 ("담배",r"담배(?: 한 갑)?",r"^(?!.*(?:냄새|냄세|탈취|디퓨저))(?=.*(?:담배|말보로|던힐))"),
 ("전기주전자 1.8L",r"(?:전기주전자|전기포트).{0,10}1[.,]8[ ]*L",r"(?=.*(?:주전자|전기포트))(?=.*(?<![0-9])1[.,]8[ ]*L)"),
 ("전기주전자",r"전기주전자|전기포트|새 주전자",r"전기주전자|전기포트|무선.{0,16}전기.{0,10}주전자"),
 ("쌈채소 약 600g",r"(?:쌈채소|채소).{0,25}600[ ]*g",r"(?=.*(?:쌈채소|모듬채소|쌈야채))(?=.*(?<![0-9])(?:[56][0-9]{2}|700)[ ]*g)"),
 ("계란 약 10구",r"(?:계란|달걀).{0,12}10[ ]*구",r"(?=.*(?:계란|달걀|유정란))(?=.*(?<![0-9])(?:[89]|1[012])[ ]*(?:구|입|알))"),
 ("뽑아 쓰는 티슈",r"뽑아[ ]*쓰는[ ]*(?:티슈|휴지)",r"뽑아[ ]*쓰|각티슈|미용[ ]*티슈"),
 ("캔맥주",r"캔[ ]*맥주",r"캔[ ]*맥주|맥주.{0,12}캔"),
 ("진미채",r"진미채",r"진미채"),
 ("볶음용 멸치",r"볶음(?:용)?[ ]*멸치|멸치[ ]*볶음",r"(?=.*멸치)(?=.*볶음)"),
 ("시금치",r"시금치",r"시금치(?!.*(?:된장국|뇨끼))"),
)
RULES=[(label,re.compile(query,re.I),re.compile(name,re.I)) for label,query,name in REQUESTS]


def request_labels(text):
    labels=[label for label,query,_ in RULES if query.search(text)]
    if "전기주전자 1.8L" in labels and "전기주전자" in labels:
        labels.remove("전기주전자")
    return labels


def supply_evidence(labels, catalog, comparisons, supply_72h):
    result = {}
    for label,_,pattern in RULES:
        if label not in labels:
            continue
        market = []
        known = 0
        for row in catalog:
            sku, name = row.get("sku"),row.get("name","")
            if not sku or not pattern.search(name):
                continue
            known+=1
            grade_prices=comparisons["prices"].get(sku,{})
            cost=comparisons["supply_costs"].get(sku,{}).get("median")
            if not supply_72h.get(sku) and not grade_prices:
                continue
            for grade in ("A","B"):
                median=grade_prices.get(grade,{}).get("median")
                floor = ((cost + 210)/.99 if row.get("kind")=="goods" else float(Decimal(str(cost))*Decimal("1.03")+300)) if cost is not None else None
                net=(net_sale(median)-cost) if median and cost is not None else None
                margin=net if floor is not None and median is not None and median>=floor else None
                if median is None and cost is None:
                    continue
                market.append(dict(sku=sku,name=name,grade=grade,median=median,cost=cost,floor=floor,margin=margin,
                                   supply_72h=supply_72h.get(sku,0)))
        market.sort(key=lambda row:(-(row["margin"] or 0),-(row["supply_72h"] or 0),row["sku"],row["grade"]))
        result[label]=dict(catalog_matches=known, candidates=market[:3])
    return result


def requests(talk, catalog, comparisons, events, now):
    attempts=[]
    for row in sorted(talk,key=lambda item:item["ts"]):
        if not now-6*HOUR<=row["ts"]<=now or not STOCKOUT.search(str(row.get("reply",""))):
            continue
        labels=request_labels(str(row.get("text") or ""))
        if labels:
            attempts.append(dict(ts=row["ts"],labels=labels))
    labels={label for row in attempts for label in row["labels"]}
    supply=defaultdict(int)
    for event in events:
        if event["kind"]=="supply" and now-3*DAY<=event["ts"]<=now and event["data"].get("sku"):
            supply[event["data"]["sku"]]+=event["data"].get("qty") or 0
    return dict(requests=attempts,market=supply_evidence(labels,catalog,comparisons,supply))


def checkouts(demand, ledger, now, covered_until):
    paid={}
    for row in ledger:
        data=row["data"]
        key=data.get("checkout_hash")
        if row["kind"]=="settle" and isinstance(key,str) and ours(data):
            paid[key]=(row["ts"],data.get("sku"),finite_amount(data))
    records={}
    for row in demand:
        data=row.get("ct")
        sku=(row.get("skus_offered") or [None])[0]
        price=(row.get("prices_offered") or [None])[0]
        if not isinstance(data,list) or len(data)!=2 or not isinstance(data[0],str) or not TOKEN_HASH.fullmatch(data[0]):
            continue
        if not now-3*DAY <= row.get("ts",0) <= now or not sku or type(price) is not int:
            continue
        key, expiry=data
        exact=paid.get(key)
        if exact:
            label="settled" if exact[1]==sku and exact[2]==price else "receipt_fields_differ"
        elif isinstance(expiry,(int,float)) and covered_until>=expiry:
            label="no_matching_settlement"
        else:
            label="pending"
        records[key]=dict(hash=key,sku=sku,price=price,issued_at=row["ts"],reservation_until=expiry,
                          settled_at=exact[0] if exact else None,status=label)
    return sorted(records.values(),key=lambda row:row["issued_at"],reverse=True)
