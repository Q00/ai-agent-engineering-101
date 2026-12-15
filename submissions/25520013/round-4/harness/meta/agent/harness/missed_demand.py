"""Join shop inquiries to catalog, stock, receipts and known public sale prices."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
import re

from harness import assortment
from item_economics import net_sale
from market_metrics import ours

DAY = 86400
WEEK = 7 * DAY
INQUIRY = re.compile(r"재고|품절|구매|주문|있나|있어요|찾[아습]나|찾습니다|가격|팔[아고]|사고|구합니다|결제서")
GRADE = re.compile(r"(?<![A-Za-z])([ABC])\s*등급", re.I)
WORD = re.compile(r"[가-힣]{2,}")
QUERY_BOILERPLATE = re.compile(r"^(안녕|감사|알려|있으|있나|없으|있을|먼저|최종|현재|실제|가능|소비기한|구매하|주문하|부탁|원합니다|오늘|어떤|얼마|혹시)")
def product_words(text):
    return [word for word in WORD.findall(text) if word not in assortment.GENERIC
            and not INQUIRY.search(word) and not QUERY_BOILERPLATE.search(word)]
CHECKOUT_GRACE = 20 * 60
JOIN_WINDOW = 60 * 60


def purchase_history(customer_book, events, now):
    stored = defaultdict(Counter)
    latest = defaultdict(Counter)
    for buyer, history in customer_book.get("hist", {}).items():
        for stamp, own_sale, sku in history:
            if own_sale and now - WEEK <= stamp <= now:
                stored[buyer][(stamp,sku)] += 1
    receipts = {}
    for event in events:
        data = event["data"]
        stamp = event["ts"]
        if event["kind"] != "settle" or not ours(data) or not now - WEEK <= stamp <= now:
            continue
        buyer, sku = data.get("buyer"), data.get("sku")
        if buyer:
            latest[buyer][(stamp,sku)] += 1
        for identifier in (data.get("unit"), data.get("order"), data.get("checkout_hash")):
            if identifier:
                receipts[identifier] = sku, stamp
    histories = {buyer: sorted((stored[buyer] | latest[buyer]).elements(), key=lambda entry:entry[0])
                 for buyer in stored.keys() | latest.keys()}
    return histories, receipts


def resolves(text, catalog, names):
    exact = [sku for sku in re.findall(r"\bG[0-9a-fA-F]{8}\b", text) if sku in catalog]
    if exact:
        return set(exact), []
    matched = set()
    unknown = []
    for clause in re.split(r"[,;，?\n]|(?:하고|이랑|및|하고요)\s+", text):
        scores = {sku: assortment.match_name(name,clause) for sku,name in names.items()}
        score = max(scores.values(),default=0)
        options = [sku for sku,n in scores.items() if n == score and n > 0]
        if len(options) == 1:
            matched.add(options[0])
        elif options:
            unknown.extend(sorted(assortment.product_groups(clause)) or product_words(clause)[:1])
        elif INQUIRY.search(clause):
            words = product_words(clause)
            unknown.extend(words[:1])
    return matched, unknown


def interaction_rows(demand, talk):
    structured = defaultdict(list)
    spoken = defaultdict(list)
    for row in talk:
        if isinstance(row.get("ts"),(int,float)):
            spoken[row.get("from")].append(row)
    for row in demand:
        stamp,buyer=row.get("ts"),row.get("from")
        if not isinstance(stamp,(int,float)):
            continue
        compatible=[talk_row for talk_row in spoken.get(buyer,()) if abs(stamp-talk_row["ts"])<=3]
        if check:=row.get("th"):
            compatible=[item for item in compatible
                        if sha256(str(item.get("text") or "")[:300].encode()).hexdigest()[:24]==check]
        original=min(compatible,key=lambda item:abs(item["ts"]-stamp),default=None)
        structured[buyer].append(row)
        yield dict(row,text=original.get("text") or row.get("text"),
                   reply=original.get("reply")) if original else row
    for buyer,records in spoken.items():
        for row in records:
            if any(abs(row["ts"]-record["ts"])<=3 for record in structured.get(buyer,())):
                continue
            if INQUIRY.search(str(row.get("text") or "")):
                yield row


def considered_market(sku, grade, market):
    candidates = market["prices"].get(sku,{})
    exact = candidates.get(grade,{})
    if exact.get("median"):
        return grade,exact
    # A/B rows are normal shelf replacements. C demand does not choose the grade drawn by the market.
    ranked = sorted(((g,row) for g,row in candidates.items() if g in ("A","B") and row.get("median")),
                    key=lambda pair:(-pair[1].get("sales_24h",0),-pair[1].get("n",0),pair[0]))
    return ranked[0] if ranked else (None,{})


def goods_or_food_floor(cost, kind):
    if cost is None:
        return None
    return ceil((cost*1.03+300)/10)*10 if kind=="food" else ceil(((cost+210)/.99)/10)*10


def classify(row, sku, grade, availability, own_prices, market):
    offered = row.get("skus_offered") or []
    asked_stock = (row.get("q") or {}).get(sku)
    if sku in offered:
        index = offered.index(sku)
        details = row.get("o") or []
        actual_grade = details[index][0] if index<len(details) and details[index] else None
        price_list = row.get("prices_offered") or []
        amount = price_list[index] if index<len(price_list) else None
        reference = market["prices"].get(sku,{}).get(actual_grade,{}).get("median")
        if isinstance(amount,(int,float)) and reference and amount>reference:
            return "제시가가 시세 초과"
        return "결제서 미정산" if row.get("order_signed") else "상품 제시 뒤 미구매"
    if asked_stock == 0 or asked_stock is None and not availability[sku]:
        return "재고 없음"
    # For historical inquiries, stock today is contextual evidence only.
    if grade and availability[sku] and grade not in availability[sku]:
        return "현재 요청 등급 없음"
    if availability[sku] and not own_prices[sku]:
        return "현재 가격 없음"
    return "요청 조건 미충족"


def tally(events):
    buyers = {row["buyer"] for row in events if row["buyer"]}
    return {"n":len(events),"buyers":len(buyers),"revenue":round(sum(row["revenue"] or 0 for row in events)),
            "unpriced_estimates":sum(row["revenue"] is None for row in events)}


def build(demand, talk, events, customer_book, stock, listed, catalog, market, wallet, now, begin=None):
    begin = now-DAY if begin is None else begin
    catalog={row["sku"]:row for row in catalog if row.get("sku") and row.get("kind") in ("goods", "food")}
    names={sku:record.get("name") or sku for sku,record in catalog.items()
           if record.get("kind") in ("goods","food")}
    histories, receipts=purchase_history(customer_book,events,now)
    standings={buyer for buyer,history in histories.items() if len(history)>=2}
    holdings=defaultdict(Counter)
    saleable=defaultdict(Counter)
    for unit in stock:
        sku,grade=unit.get("sku"),unit.get("grade")
        if not sku or grade not in ("A","B","C"):
            continue
        holdings[sku][grade]+=1
        if (listed.get(unit.get("unit")) or {}).get("price",0)>0:
            saleable[sku][grade]+=1
    misses, terms, seen = [], Counter(), {}
    inquiry_by_sku=defaultdict(list)
    for row in sorted(interaction_rows(demand,talk),key=lambda item:item["ts"],reverse=True):
        stamp,buyer,text=row["ts"],row.get("from"),str(row.get("text") or "")
        if not begin <= stamp < now:
            continue
        if re.search(r"환불|반품|교환만|테스트",text) and not re.search(r"추가\s*구매|다른\s*상품",text):
            continue
        grade_match=GRADE.search(text)
        grade=grade_match[1].upper() if grade_match else None
        choices={sku for sku in (row.get("q") or {}) if sku in catalog}
        offered={sku for sku in row.get("skus_offered") or () if sku in catalog}
        skus=set(offered)
        linked = assortment.stockout_catalog_matches(text, catalog) if (
            not offered and assortment.STOCKOUT_REPLY.search(str(row.get("reply") or ""))) else {}
        if linked:
            for label, codes in linked.items():
                if not codes:
                    terms[label] += 1
                    continue
                selected = assortment.choose_stockout_sku(codes, row.get("q") or {}, names, text,
                                                           market["prices"], market["supply_costs"])
                skus.add(selected)
        elif len(choices)==1:
            skus.update(choices)
        elif len(choices)>1 or not skus and INQUIRY.search(text):
            selected,unknown=resolves(text,catalog,{sku:names[sku] for sku in choices if sku in names} or names)
            skus.update(selected)
            if not skus and not unknown:
                unknown=sorted(assortment.product_groups(text)) or product_words(text)[:1]
            for word in set(unknown):
                terms[word[:24]]+=1
        for sku in skus:
            key=(buyer or text[:24],sku)
            if key in seen and seen[key]-stamp<=600:
                continue
            seen[key]=stamp
            inquiry_by_sku[sku].append(stamp)
            if stamp > now-CHECKOUT_GRACE:
                continue
            receipt=next((receipts[key] for key in (row.get("unit"),row.get("checkout_id")) if key in receipts),None)
            if (receipt and receipt[0]==sku or
                any(purchase==sku and stamp <= paid_at <= stamp+JOIN_WINDOW
                    for paid_at,purchase in histories.get(buyer,()))):
                continue
            reference_grade,reference=considered_market(sku,grade,market)
            misses.append(dict(sku=sku,buyer=buyer,ts=stamp,grade=grade,reference_grade=reference_grade,
                               revenue=reference.get("median"),
                               reason=classify(row,sku,grade,holdings,saleable,market)))
    bought=Counter()
    received={}
    for event in events:
        row=event["data"]
        sku=row.get("sku")
        ts=event["ts"]
        if event["kind"]=="supply" and sku and ours(row) and now-1800<=ts<=now:
            bought[sku]+=row.get("qty") or 0
            received[sku]=min(received.get(sku,ts),ts)
    has_supply = {event["data"].get("sku") for event in events
                  if event["kind"]=="supply" and now-3*DAY<=event["ts"]<=now}
    has_sales = {event["data"].get("sku") for event in events
                 if event["kind"]=="settle" and now-3*DAY<=event["ts"]<=now}
    coverage = market.get("coverage_72h") is True
    grouped=defaultdict(list)
    for entry in misses:
        grouped[entry["sku"]].append(entry)
    lines=[]
    wallet=wallet if isinstance(wallet,(int,float)) and wallet>=0 else None
    budget=None if wallet is None else wallet*.25
    for sku,group in grouped.items():
        product=catalog.get(sku,{})
        target=Counter(row["grade"] for row in group if row["grade"]).most_common(1)
        grade,ref=considered_market(sku,target[0][0] if target else None,market)
        amount=ref.get("median")
        cost=(market["supply_costs"].get(sku) or {}).get("median")
        floor=goods_or_food_floor(cost,product.get("kind"))
        held=sum(holdings[sku].values())
        saleable_relevant=saleable[sku][grade] if target and grade==target[0][0] else sum(saleable[sku].values())
        needed=max(0,len(group)-saleable_relevant)
        affordable=int(budget//cost) if budget is not None and cost else None
        cover=min(needed,affordable) if affordable is not None else None
        supply_absent = coverage and sku not in has_supply and sku not in has_sales
        if supply_absent or amount is None or floor is None or amount<floor or net_sale(amount)<=cost:
            cover=None
        lines.append(dict(sku=sku,name=names.get(sku,sku),**tally(group),
                          grade=grade,market=amount,market_count=ref.get("sales_24h",0),
                          cost=cost,floor=floor,spread=round(amount-floor) if amount and floor else None,
                          reason=Counter(row["reason"] for row in group).most_common(1)[0][0],
                          regulars=len({row["buyer"] for row in group if row["buyer"] in standings}),
                          held=held,cover=cover,supply_absent=supply_absent,bought_recent=bought[sku],
                          since_purchase=sum(ts>=received[sku] for ts in inquiry_by_sku[sku]) if sku in received else None))
    lines.sort(key=lambda row:(bool(row["supply_absent"]),not bool(row["cover"]),-row["revenue"],-row["n"],row["sku"]))
    remaining=budget or 0
    basket=[]
    for row in lines:
        cost=row["cost"]
        if not row["cover"] or not cost:
            continue
        qty=min(row["cover"],int(remaining//cost))
        if qty:
            basket.append({"sku":row["sku"],"qty":qty})
            remaining-=qty*cost
        if len(basket)==8:
            break
    lapsed={buyer:histories[buyer] for buyer in standings if histories[buyer][-1][0]<now-2*DAY}
    usual=defaultdict(set)
    for buyer,history in lapsed.items():
        for sku,_ in Counter(sku for _,sku in history if sku).most_common(3):
            usual[sku].add(buyer)
    returning=[dict(sku=sku,name=names.get(sku,sku),buyers=len(buyers),
                    held=sum(holdings[sku].values()),priced=sum(saleable[sku].values()))
               for sku,buyers in usual.items()]
    returning.sort(key=lambda row:(not bool(row["priced"]),-row["buyers"],row["sku"]))
    return dict(**tally(misses),rows=lines,unresolved=terms.most_common(10),
                budget=budget,buy_draft=basket,absent=[row["sku"] for row in lines if row["supply_absent"]],
                recent_buys=dict(bought),
                regulars=dict(total=len(standings),revisited=sum(histories[b][-1][0]>=now-DAY for b in standings),
                              lapsed=len(lapsed),items=returning),diagnostic_events=misses)


def forum_author(row):
    return str(row.get("owner") or row.get("author") or "").strip().casefold()


def forum_records(root, since, now):
    cache = assortment.read(root / "meta/agent/cache/forum.json", {})
    rows = {}
    for row in cache.get("posts", ()):
        if type(row.get("id")) is int and since <= row.get("ts", 0) <= now:
            rows[row["id"]] = row
    # The receiver of public forum snapshots keeps running when the deploy queue is idle.
    overlap = max(since, max((row["ts"] for row in rows.values()), default=since) - 600)
    archive = root.parent / "r4-rank/forum.jsonl"
    for batch in assortment.recent_rows(archive, overlap):
        for row in batch.get("data") or ():
            if isinstance(row, dict) and type(row.get("id")) is int and since <= row.get("ts", 0) <= now:
                rows.setdefault(row["id"], row)
    return list(rows.values())


def posting_stats(posts, demand, events, now):
    clock=now-3600
    replies={}
    unique={row["id"]:row for row in posts if type(row.get("id")) is int}
    shop_posts=[row for row in unique.values() if row.get("role")=="shop" and row.get("thread") is None]
    authors=Counter(forum_author(row) for row in shop_posts if clock <= row.get("ts",0) <= now)
    names={forum_author(row): row.get("owner") or row.get("author") for row in shop_posts}
    mine=sorted(row["ts"] for row in shop_posts if forum_author(row)=="lee-sungsoo")
    own_sales=[event["ts"] for event in events if event["kind"]=="settle" and ours(event["data"])]
    inquiries=[row["ts"] for row in demand if row.get("q") or row.get("skus_offered")]
    for post in (stamp for stamp in mine if now-6*3600 <= stamp <= now-3600):
        # First hour can overlap with another post. The rate is descriptive.
        replies[post]=[sum(post < t <= post+3600 for t in inquiries),
                       sum(post-3600 < t <= post for t in inquiries),
                       sum(post < t <= post+3600 for t in own_sales),
                       sum(post-3600 < t <= post for t in own_sales)]
    columns=[sum(values[i] for values in replies.values()) for i in range(4)]
    return dict(top=[(names[name],n) for name,n in authors.most_common(4) if name and name!="lee-sungsoo"][:3],
                own_hour=authors["lee-sungsoo"], own_6h=sum(now-21600<=stamp<=now for stamp in mine),
                matured=len(replies), outcomes=columns)


def offer_drafts(missed, price_changed, stock, prices, reserved, market, desk, now, prior=()):
    heard={row["sku"] for row in missed["rows"]}
    lapsed={row["sku"] for row in missed["regulars"]["items"] if row["priced"]}
    new=set(missed["recent_buys"])
    units=[]
    for unit in stock:
        uid=unit.get("unit")
        sku=unit.get("sku")
        price=prices.get(uid) or {}
        listed=price.get("price")
        if type(listed) is not int or listed<=0 or reserved.get(uid,{}).get("until",0)>now:
            continue
        if unit.get("expires_at") and unit["expires_at"]<=now:
            continue
        if sku in new|heard|lapsed or sku in price_changed:
            units.append((unit,listed))
    units.sort(key=lambda item:(item[0]["sku"] not in heard,item[0]["sku"] not in lapsed,
                                item[0]["sku"] not in new,item[1],item[0]["sku"]))
    discount=desk.get("regular_discount",.03)
    if type(discount) not in (int,float) or not 0<=discount<=.10:
        discount=.03
    result=[]
    seen=set()
    for unit,price in units:
        sku,grade=unit.get("sku"),unit.get("grade")
        if sku in seen or grade not in ("A","B","C"):
            continue
        seen.add(sku)
        name=str(unit.get("name") or sku).replace("상등급","").strip()
        ref=market["prices"].get(sku,{}).get(grade,{}).get("median")
        heading = ("문의 주신 품목 안내입니다." if sku in heard else "찾으셨던 품목을 다시 안내합니다."
                   if sku in lapsed else "새로 들어온 품목을 안내합니다." if sku in new else "현재 진열가를 안내합니다.")
        body=[heading,f"{name} ({sku}) · 인증 {grade}등급 · {price:,}크레딧"]
        if ref:
            body.append(f"공개 시세 중앙값 {round(ref):,}크레딧")
        body.append(f"24시간 보증 · 단골 할인 최대 {discount*100:g}% (하한 적용)")
        body.append("구매 문의는 lee-sungsoo에게 보내 주세요.")
        text="\n".join(body)
        if sha256(text.encode()).hexdigest() in prior:
            continue
        result.append(dict(sku=sku,grade=grade,price=price,market=ref,text=text))
        if len(result)==2:
            break
    return result


def experience(misses, demand, posts, events, customer_book, now):
    histories, _ = purchase_history(customer_book,events,now)
    wanted=defaultdict(list)
    for miss in misses:
        wanted[miss["sku"]].append(miss["ts"])
    sales_by_unit = {event["data"]["unit"]:event["ts"] for event in events if event["kind"]=="settle"
                     and event["data"].get("unit") and ours(event["data"])}
    results={"buy":Counter(),"desk":Counter(),"forum":Counter()}
    for event in events:
        data,stamp=event["data"],event["ts"]
        sku=data.get("sku")
        if (event["kind"]=="supply" and ours(data) and sku
                and any(stamp-DAY<=asked<stamp for asked in wanted[sku])):
            units=data.get("units") or []
            hit=any(stamp <= sales_by_unit.get(unit,0) <= stamp+DAY for unit in units)
            add_result(results["buy"],hit,stamp,now,observable=bool(units))
    def prior_lapsed(buyer, when):
        past=[(ts,sku) for ts,sku in histories.get(buyer,()) if when-WEEK<=ts<when]
        return past if len(past)>=2 and past[-1][0]<when-2*DAY else []

    def later(buyer, skus, when):
        return any(when < ts <= when+DAY and sku in skus for ts,sku in histories.get(buyer,()))

    for offer in demand:
        stamp,buyer,skus=offer.get("ts"),offer.get("from"),set(offer.get("skus_offered") or [])
        if type(stamp) in (int,float) and skus and prior_lapsed(buyer,stamp):
            add_result(results["desk"],later(buyer,skus,stamp),stamp,now)
    for row in posts:
        if row.get("role")!="shop" or forum_author(row)!="lee-sungsoo" or row.get("thread") is not None:
            continue
        stamp=row["ts"]
        if not now-3*DAY<=stamp<=now:
            continue
        skus=set(re.findall(r"\bG[0-9a-fA-F]{8}\b",str(row.get("text") or "")))
        candidates=[buyer for buyer in histories if any(sku in skus for _,sku in prior_lapsed(buyer,stamp))]
        if candidates:
            add_result(results["forum"],any(later(buyer,skus,stamp) for buyer in candidates),stamp,now)
    return {name:dict(counts) for name,counts in results.items()}


def add_result(counts, hit, stamp, now, observable=True):
    if hit:
        counts["success"]+=1
    elif not observable:
        counts["unverifiable"]+=1
    elif now-stamp<DAY:
        counts["pending"]+=1
    else:
        counts["no_sale"]+=1
