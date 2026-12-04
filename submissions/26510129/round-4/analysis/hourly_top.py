#!/usr/bin/env python3
"""Hourly settles, settle credits (open sales only) and stock bought for the top board shops since 12-04 08:00. Read-only.

    python analysis/hourly_top.py <cache dir with ledger.json>
"""
import json,time,collections,urllib.request,sys
C=sys.argv[1].rstrip("/")
L=json.load(open(C+"/ledger.json"))
after=L[-1]["seq"]
while True:
    p=json.load(urllib.request.urlopen(urllib.request.Request(f"https://market.ourolabs.ai/api/ledger?after={after}",headers={"user-agent":"market-study/1.0"}),timeout=90))
    L+=p
    if len(p)<500: break
    after=p[-1]["seq"]
json.dump(L,open(C+"/ledger.json","w"),ensure_ascii=False)
L=[e for e in L if e.get("round")==4]
url2name={}
for e in L:
    d=e["data"]
    if e["kind"]=="join" and d.get("role")=="shop" and d.get("url"): url2name[d["url"].rstrip("/")]=d["name"]
nm=lambda s: url2name.get((s or "").rstrip("/"), s)
TOP=["정직한 Daintlab마트","SUNGJINHO","아마-ZONE","lee-sungsoo","Kiro Select 가구·가전","jiseokkk","yms979"]
short={"정직한 Daintlab마트":"Daint","SUNGJINHO":"SUNG","아마-ZONE":"AMA","lee-sungsoo":"lee","Kiro Select 가구·가전":"Kiro","jiseokkk":"US","yms979":"yms"}
t0=time.mktime(time.strptime("2026-12-04 08:00","%Y-%m-%d %H:%M"))
now=L[-1]["ts"]-395
print("hour  | "+" | ".join(f"{short[s]:>12}" for s in TOP)+" | market")
h=t0
while h<now:
    row=[]
    for s in TOP:
        st=[e for e in L if e["kind"]=="settle" and h<=e["ts"]-395<h+3600 and nm(e["data"].get("shop"))==s]
        sup=sum(e["data"].get("total",0) for e in L if e["kind"]=="supply" and h<=e["ts"]-395<h+3600 and nm(e["data"].get("shop"))==s)
        row.append(f"{len(st):>3} {sum(e['data'].get('amount',0) for e in st)/1000:>4.0f}k/{sup/1000:>3.0f}")
    m=sum(1 for e in L if e["kind"]=="settle" and h<=e["ts"]-395<h+3600)
    print(time.strftime('%m-%d %H',time.localtime(h))+" | "+" | ".join(row)+f" | {m}")
    h+=3600
print("cells: settles, settle credits k / supply spent k")
