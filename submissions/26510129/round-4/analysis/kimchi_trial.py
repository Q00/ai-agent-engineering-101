#!/usr/bin/env python3
"""Kimchi trial (G02f9f99c) at 17 hours, for the question "raise its target?" (12-02 13:10). Read-only.

    python analysis/kimchi_trial.py <cache folder>   (ledger.json, ledger-tail-now.json as analysis/standing.py --cache leaves them)
"""
import collections, json, time, urllib.request, statistics as st
MARKET="https://market.ourolabs.ai"; UA={"user-agent":"market-study/1.0"}
import sys, os
S=sys.argv[1].rstrip("/"); R4=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..")
SKU="G02f9f99c"
def get(p):
    with urllib.request.urlopen(urllib.request.Request(MARKET+p,headers=UA),timeout=90) as r:return json.load(r)
old=json.load(open(S+"/ledger.json")); tail=json.load(open(S+"/ledger-tail-now.json"))
after=tail[-1]["seq"]
while True:
    page=get(f"/api/ledger?after={after}")
    rows=page if isinstance(page,list) else page.get("entries") or page.get("ledger") or page.get("rows") or []
    if not rows:break
    tail+=rows; after=rows[-1]["seq"]
    if len(rows)<50:break
json.dump(tail,open(S+"/ledger-tail-now.json","w"),ensure_ascii=False)
L=[e for e in old+tail if e.get("round")==4]
seen=set();L=[e for e in L if not (e["seq"] in seen or seen.add(e["seq"]))]
url2name={}
for e in L:
    d=e["data"]
    if e["kind"]=="join" and d.get("role")=="shop" and d.get("url"):url2name[d["url"].rstrip("/")]=d["name"]
name=lambda u:url2name.get((u or "").rstrip("/"),u)
T0=time.mktime(time.strptime("2026-12-01 20:02","%Y-%m-%d %H:%M"))+395
now=L[-1]["ts"]; hrs=(now-T0)/3600
print(f"ledger to seq {L[-1]['seq']} ({time.strftime('%m-%d %H:%M',time.localtime(now-395))} lab time); window {hrs:.1f} h")
sup=collections.Counter(); unitshop={}; supcost=collections.defaultdict(list)
for e in L:
    d=e["data"]
    if e["kind"]=="supply" and d.get("sku")==SKU and d.get("qty"):
        for u in d.get("units") or []:
            if isinstance(u,str):unitshop[u]=name(d["shop"])
        if e["ts"]>T0:
            sup[name(d["shop"])]+=d["qty"]; supcost[name(d["shop"])].append(d["total"]/d["qty"])
sold=collections.Counter(); price=collections.defaultdict(list); sealed_all=0
hourly=collections.Counter()
for e in L:
    if e["ts"]<=T0 or e["kind"]!="settle":continue
    d=e["data"]
    if d.get("sealed"):sealed_all+=1;continue
    if (d.get("sku") or d.get("item"))==SKU:
        s=name(d["shop"]); sold[s]+=1; price[s].append(d["amount"])
        hourly[time.strftime('%H',time.localtime(e["ts"]-395))]+=1
exp=collections.Counter()
for e in L:
    if e["ts"]>T0 and e["kind"]=="expire":
        d=e["data"]
        for i,s in enumerate(d.get("skus") or []):
            if s==SKU:exp[name(d.get("shop"))]+=1
print("unsealed settles of kimchi since 20:02:",sum(sold.values()),"| all sealed settles in that time (any product):",sealed_all)
print("shop | bought (supply) | median cost | sold (unsealed) | median price | expired")
for s in sorted(set(sup)|set(sold)|set(exp),key=lambda s:-(sold[s]+sup[s])):
    print(f"  {str(s)[:20]:<20} {sup[s]:>4} | {st.median(supcost[s]) if supcost[s] else 0:>7,.0f} | {sold[s]:>4} | {st.median(price[s]) if price[s] else 0:>7,.0f} | {exp[s]}")
print("market unsealed kimchi sales by lab hour:",dict(sorted(hourly.items())))
shops=get("/api/shops")
lst=shops if isinstance(shops,list) else shops.get("shops",[])
print("current kimchi stock by shop:")
for sh in lst:
    st_=sh.get("stock") or sh.get("inventory") or {}
    q=st_.get(SKU) if isinstance(st_,dict) else sum(1 for x in st_ if (x.get("sku") if isinstance(x,dict) else None)==SKU)
    if q:print("  ",sh.get("name"),q)

# ---- our side: buys, sales, asks, and units refused for hours after the agent raised min_hours at 01:38
import datetime
f=lambda t:datetime.datetime.fromtimestamp(t).strftime('%m-%d %H:%M')
T1=1796122937; REVERT=1796143134
plan=json.load(open(R4+"/plan.json",encoding="utf-8"))
print("\nour kimchi: buys")
for l in open(R4+"/logs/react.jsonl",encoding="utf-8"):
    try:r=json.loads(l); o=json.loads(r.get("observation") or "{}").get("result") or {} if r.get("action")=="window_buyer" and r["ts"]>T1 else {}
    except (ValueError,AttributeError):continue
    for x in o.get("bought") or []:
        if x.get("sku")==SKU:print("  ",f(r["ts"]),x["grade"],x["cost"],x["hours_left"])
print("our kimchi: sales")
for l in open(R4+"/logs/sales.jsonl",encoding="utf-8"):
    r=json.loads(l)
    if r.get("sku")==SKU and r["ts"]>T1:print("  ",f(r["ts"]),r["price"],r["unit_cost"])
talk=[json.loads(l) for l in open(R4+"/logs/talk.jsonl",encoding="utf-8") if l.strip()]
k=[r for r in talk if r["ts"]>T1 and "김치" in r.get("text","") and not r["from"].startswith(("owner","probe","사장"))]
print(f"customer messages naming 김치: {len(k)} from {len({r['from'] for r in k})} customers; answered '총각김치 2kg: 지금 없습니다' {sum('총각김치 2kg: 지금 없습니다' in (r.get('reply') or '') for r in k)}; with a kimchi checkout {sum('결제서: 총각김치' in (r.get('reply') or '') for r in k)}")
P={"G5e1cf31d":54,"Gab7c8b3d":54,"Ge0830546":54,"G0011e806":54,SKU:90}
seen={}
for l in open(R4+"/logs/react.jsonl",encoding="utf-8"):
    try:r=json.loads(l); o=json.loads(r.get("observation") or "{}").get("result") or {} if r.get("action")=="window_buyer" and r["ts"]>REVERT else {}
    except (ValueError,AttributeError):continue
    for x in o.get("declined") or []:
        s=x.get("sku")
        if s in P and x.get("why")=="남은 시간 부족" and x["grade"] in plan[s]["buy"] and x["cost"]<=plan[s]["max_cost"][x["grade"]] and x["hours_left"]>=P[s]:
            seen.setdefault((s,x["grade"],x["cost"],round((r["ts"]/3600+x["hours_left"])/2)),(f(r["ts"]),plan[s]["short"],x["grade"],x["cost"],x["hours_left"]))
print(f"\ngood units refused only for hours since the agent's own plan change at {f(REVERT)} (54 h / 90 h -> 62.4 h / 109.2 h), that the approved floors accept: {len(seen)}")
for v in sorted(seen.values()):print("  ",v)
