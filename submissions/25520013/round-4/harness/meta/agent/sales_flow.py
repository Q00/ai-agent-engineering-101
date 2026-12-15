"""Sales stages over adjacent KST windows, using only verified local outcomes."""
import json
import re
from pathlib import Path
from collections import Counter
import sealed_ledger


def unmet_reply(reply):
    text=(reply or "").strip()
    return (text.startswith("조건에 맞는 재고가 없습니다") or
            (text.startswith("환불 확인") and text.endswith("조건에 맞는 재고가 없습니다.")))


def period(talk, demand, events, end, seconds=10800):
    def inside(i):
        return end-seconds <= i.get("ts",0) < end
    t = list(filter(inside,talk))
    d = list(filter(inside,demand))
    l = [e["data"] for e in events if inside(e) and e["kind"]=="settle"]
    own = [i for i in l if sealed_ledger.is_ours(i)]
    offers = [i for i in d if i.get("skus_offered")]
    signed = [i for i in offers if i.get("order_signed")]
    hashes = {i["ct"][0] for i in signed if i.get("ct")}
    paid = sum(i.get("checkout_hash") in hashes for i in own)
    stockouts = [i for i in t if unmet_reply(i.get("reply"))]
    def pct(a,b):
        return round(100*a/b,2) if b else None
    revenue = sum(i["amount"] for i in own) if all(type(i.get("amount")) is int for i in own) else None
    confirmed=sum(i["amount"] for i in own if type(i.get("amount")) is int)
    pending=sum(type(i.get("amount")) is not int for i in own)
    return dict(confirmed=confirmed,pending=pending,end=end, visitors=len({i["from"] for i in t if i.get("from")}), inquiries=len(t),
                demand=len(d), offers=len(offers), signed=len(signed), matched=paid,
                offer_pct=pct(len(offers),len(t)), paid_pct=pct(paid,len(signed)),
                stockouts=len(stockouts), stockout_pct=pct(len(stockouts),len(t)),
                sales=len(own), revenue=revenue, market=len(l), share_pct=pct(len(own),len(l)),
                unresolved=sum(not i.get("checkout_hash") for i in own))


def coverage(stock,prices,reserved,card,now):
    live=set()
    for u in stock["units"]:
        uid=u["unit"]
        price=prices.get(uid,{}).get("price")
        if (u.get("expires_at") is not None and u["expires_at"]<=now or
                reserved.get(uid,{}).get("until",0)>now or type(price)!=int or price<=0
                or not u.get("sku") or u.get("grade") not in ("A","B","C")):
            continue
        live.add((u["sku"],u["grade"],price))
    listing={(i["sku"],i["grade"],i["price"]) for i in card.get("products",[])}
    return dict(available=len(live),listed=len(listing),missing=len(live-listing),
                stale=len(listing-live),missing_skus=sorted({i[0] for i in live}-{i[0] for i in live&listing}))


def audit(react,end):
    # Only compare labeled values with an identical basis within two minutes.
    last={}
    flags=Counter()
    samples=[]
    counts=Counter()
    for r in react:
        if not end-10800<=r.get("ts",0)<end:
            continue
        tool=r.get("action")
        if tool not in ("look","buy","price","forum","customers","inspect_supply"):
            continue
        out=r.get("observation","")
        try:
            if isinstance(out,str): out=json.loads(out)
        except ValueError:
            continue
        if not isinstance(out,dict) or not isinstance(out.get("result"),str):continue
        msg=out["result"]
        if tool=="forum" and (r.get("args") or {}).get("mode") in ("post","card"):
            mode=r["args"]["mode"]
            counts[mode]+=1
            counts[mode+"_fail"]+=int(msg.startswith("FAIL"))
        for line in msg.splitlines():
            if " → " in line: line=line.split(" → ")[0]
            if re.search(r"무조건|반드시 (?:매입|인하)|지금 사야|최우선 매입|추천 수량",line):
                flags["방향 단정 검토"]+=1
            if re.search(r"마감판매.*n0\b|회수 시각(?!.*(?:추정|예상|미확인))|Δ(?!.*(?:원|가격|대비))",line):
                flags["표본·단위·추정 표기 검토"]+=1
            match=re.search(r"(G[0-9a-f]{8})[ /]([ABC]) (?:현재|진열가) ([\d,]+)(?=원| |$)",line)
            if not match: continue
            sku,g,value=match.groups()
            key=(sku,g)
            price=int(value.replace(",",""))
            old=last.get(key)
            if old and old[0]!=tool and 0<=r["ts"]-old[1]<=120 and price!=old[2]:
                flags["화면 간 진열가 차이(실제 변경 확인)"]+=1
                samples.append([sku,g,*old,tool,r["ts"],price])
            last[key]=(tool,r["ts"],price)
    return dict(flags=dict(flags),examples=samples[-5:],actions=dict(counts),price_keys=len(last))


def revenue_label(r):
    if r["revenue"] is not None:return str(r["revenue"])
    if "confirmed" not in r:return "금액 미확인"
    return f'확인분 {r["confirmed"]}(금액 대기 {r["pending"]}건)'


def number(v):
    return "미확인" if v is None else str(v)


def compare(prev,cur,card,audit):
    reasons=[]
    if cur["sales"]<prev["sales"] or (cur["share_pct"] or 0)<(prev["share_pct"] or 0) or (
        cur["revenue"] is not None and prev["revenue"] is not None and cur["revenue"]<prev["revenue"]):
        if cur["visitors"]<prev["visitors"] or cur["inquiries"]<prev["inquiries"]:
            reasons.append(f'유입 {prev["visitors"]}→{cur["visitors"]}명 문의 {prev["inquiries"]}→{cur["inquiries"]}건, forum 카드 누락 {card["missing"]}·불일치 {card["stale"]}와 게시 실패 점검')
        if cur["inquiries"] and (cur["offer_pct"] or 0)<(prev["offer_pct"] or 0):
            reasons.append(f'제시율 {number(prev["offer_pct"])}→{number(cur["offer_pct"])}%, 조건 미충족 {cur["stockouts"]}건, look·buy 품절과 매칭 구분')
        if not cur["unresolved"] and not prev["unresolved"] and cur["signed"] and (cur["paid_pct"] or 0)<(prev["paid_pct"] or 0):
            reasons.append(f'결제율 {number(prev["paid_pct"])}→{number(cur["paid_pct"])}%, price 동급 가격·결제서 연결 누락 확인')
        if not reasons:
            reasons.append("객단가·시장 분모·결제 지연과 누락 확인")
    if cur["unresolved"] or prev["unresolved"]:
        reasons.append("봉인·결제 연결 대기, 재구매와 결제율 판정 보류")
    elif cur.get("prior_buyers") and prev.get("prior_buyers") and cur["returning"]*prev["prior_buyers"]<prev["returning"]*cur["prior_buyers"]:
        reasons.append(f'직전 구매자 재문의 {cur["returning"]}/{cur["prior_buyers"]}명, 불만·재고·단골 응대 확인')
    if cur.get("nonpositive"):
        reasons.append(f'수수료 후 원가 이하 {cur["nonpositive"]}/{cur["margin_n"]}건, 가격 하한·처분·비용 확인')
    if audit["flags"]:
        reasons.append("관찰 점검 "+" ".join(f"{k} {v}" for k,v in audit["flags"].items()))
    if not reasons:return ""
    return f'판매3h {prev["sales"]}→{cur["sales"]}건, 매출 {revenue_label(prev)}→{revenue_label(cur)}, 점유율 {number(prev["share_pct"])}→{number(cur["share_pct"])}% · '+" / ".join(reasons)


def measure(agent,ledger,end,jl):
    root=Path(agent)
    def data(p): return json.loads((root/p).read_text())
    events=sealed_ledger.hydrate_rows([e for e in jl(ledger,100000) if end-43200<=e["ts"]<end],agent)
    t=jl(str(root/"logs/talk.jsonl"),2000)
    d=jl(str(root/"data/demand.jsonl"),2000)
    prev,cur=[period(t,d,events,end-delay) for delay in (10800,0)]
    book=jl(str(root/"data/book.jsonl"),1000)
    for period_data in (prev,cur):
        period_data.update(customer_outcomes(t,events,book,period_data["end"]))
    card=coverage(data("data/stock.json"),data("data/prices.json"),data("data/reserved.json"),data("card.json"),end)
    checks=audit(jl(str(root/"logs/react.jsonl"),3000),end)
    try:
        cross=cross_check(data("data/market_comparisons.json"),data("data/market_observations.json"))
        checks["cross"]=cross
        if cross.get("difference_count"):
            checks["flags"]["동시점 자사·공개 24h/중앙·표본 불일치"]=cross["difference_count"]
    except (ValueError,KeyError,OSError,TypeError):
        checks["cross"]={"state":"집계 미확인"}
    candidate=compare(prev,cur,card,checks)
    reviewed=matured(agent,t,d,events,book,end)
    return dict(matured=reviewed,previous=prev,current=cur,card=card,audit=checks,candidate=candidate,
                basis="수신 전체(환불 포함), 조건 미충족 답변, 같은 창 checkout 해시 연결, 카드 현재 SKU·등급·가격 조합")


def summary(flow):
    if not flow:return []
    p,c=flow["previous"],flow["current"]
    def row(r):
        return f'{r["visitors"]}명 {r["inquiries"]}→{r["offers"]}→{r["signed"]}→{r["matched"]}건 · 조건 미충족 {r["stockouts"]} · 정산 {r["sales"]}/{r["market"]}({number(r["share_pct"])}%) 매출 {revenue_label(r)}'
    def repeat(r):
        return f'앞 3h 구매 {r["prior_buyers"]}명 중 재문의 {r["returning"]}명·재구매 {r["repeat"]}명, 판매액−가게수수료−매입원가 {number(r["margin"])} ({r["margin_n"]}건, 0 이하 {r["nonpositive"]}건)'
    k=flow["card"]
    reviewed=flow.get("matured",[])
    detail="최근 3h 평가 도래 "+str(len(reviewed))+"건"
    if reviewed:
        r=reviewed[-1]
        detail+=f' · {r["version"]} 전후 3h {r["result"]} ({r["scope"]}) · 전체 sales_flow.matured'
    return ["## 판매 3h · 유입 문의→제시→서명→같은 창 결제(환불 문의 포함)",
            "직전 "+row(p),"최근 "+row(c),
            "직전 "+repeat(p),"최근 "+repeat(c),"구간 비교 "+verdict(p,c)+" · 보관·환불 제외, 배포 영향 분리 필요",
            f'현재 카드 누락 {k["missing"]}/{k["available"]}조합 · 불일치 {k["stale"]} · 미연결 정산 {c["sales"]-c["matched"]}건',
            detail,"도구·관찰 개선 후보 "+(flow["candidate"] or "없음")+" · measure.json sales_flow에서 원인 검증. 전후 차이는 인과 미확정."]


def enqueue(queue,flow,now):
    slot=int(now//10800)
    if queue.get("sales_review_slot")==slot or not flow.get("candidate"):
        return False
    queue.setdefault("candidates",[]).append(f'[판매 점검 {slot}] '+flow["candidate"][:370])
    queue["sales_review_slot"]=slot
    return True

def customer_outcomes(talk,events,book,end,seconds=10800):
    start=end-seconds
    def buyers(a,b):
        return [e["data"] for e in events if e["kind"]=="settle" and a<=e["ts"]<b and sealed_ledger.is_ours(e["data"])]
    previous={i["buyer"] for i in buyers(start-seconds,start) if i.get("buyer")}
    contacts={i["from"] for i in talk if start<=i.get("ts",0)<end and i.get("from")}
    sales=buyers(start,end)
    current={i["buyer"] for i in sales if i.get("buyer")}
    costs={u["unit"]:u["cost"] for r in book if isinstance(r.get("sold"),list)
           for u in r["sold"] if isinstance(u,dict) and u.get("unit") and type(u.get("cost")) is int}
    gains=[i["amount"]-i["shop_fee"]-costs[i["unit"]] for i in sales if i.get("unit") in costs
           and type(i.get("amount")) is int and type(i.get("shop_fee")) is int]
    return dict(buyers=len(current),prior_buyers=len(previous),returning=len(contacts&previous),
                repeat=len(current&previous),margin=sum(gains) if gains else None,margin_n=len(gains),
                nonpositive=sum(v<=0 for v in gains))


def verdict(p,c):
    def delta(k):
        if k=="repeat" and (p["unresolved"] or c["unresolved"]):return "?"
        if p.get(k) is None or c.get(k) is None:return "?"
        return "↑" if c[k]>p[k] else "↓" if c[k]<p[k] else "="
    return " ".join(k+delta(v) for k,v in [("유입","visitors"),("정산","sales"),("매출","revenue"),("점유","share_pct"),("재구매","repeat")])

def matured(agent,t,d,events,book,end):
    deployments=json.loads((Path(agent).parent/"meta/deploys.json").read_text())
    stamps=[(r.get("restarted_at"),r.get("version")) for r in deployments if r.get("restarted_at")]
    result=[]
    for when,version in stamps:
        if not end-21600<when<=end-10800:continue
        adjacent=[v for stamp,v in stamps if v!=version and when-10800<=stamp<when+10800]
        before,after=[period(t,d,events,b) for b in (when,when+10800)]
        for part in (before,after):
            part.update(customer_outcomes(t,events,book,part["end"]))
        result.append(dict(version=version,at=when,overlap=adjacent,before=before,after=after,
                           result=verdict(before,after),scope="동시 변경 포함" if adjacent else "전후 관측"))
    return result

def cross_check(market,snapshot):
    """Join only simultaneous published snapshots, maintaining distinct populations."""
    if not market.get('as_of') or market.get('as_of')!=snapshot.get('as_of'):
        return dict(state="서로 다른 갱신 시각",checked=0,differences=[])
    n=0
    diff=[]
    for r in snapshot.get("market_shares",[]):
        s,g=r["sku"],r["grade"]
        cell=market.get("prices",{}).get(s,{}).get(g)
        n+=1
        if not cell:
            diff.append([s,g,"비교표 누락"])
            continue
        for a,b in (("ours_24h","own_units"),("sales_24h","market_units"),("n","price_n"),("median","market_price"),("hours","hours")):
            if cell.get(a)!=r.get(b):
                diff.append([s,g,a,cell.get(a),r.get(b)])
    return dict(state="동시점",checked=n,differences=diff[:10],difference_count=len(diff))
