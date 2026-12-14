import json,time,urllib.request,datetime as D,subprocess
B="https://market.ourolabs.ai/api"
get=lambda p: json.load(urllib.request.urlopen(B+p,timeout=30))
def last_seq():
    a=0
    while True:
        L=get(f"/ledger?after={a}")
        if len(L)<500: return L[-1]["seq"] if L else a
        a=L[-1]["seq"]
start=last_seq(); t0=time.time(); seen=[]
while time.time()-t0<1800:
    url=next(s["card"]["url"] for s in get("/board")["shops"] if s["name"]=="cheapest-in-town")
    for e in get(f"/ledger?after={start}"):
        d=e["data"]
        if e["kind"]=="settle" and d.get("shop")==url and e["seq"] not in seen:
            seen.append(e["seq"]); print(D.datetime.now().strftime("%H:%M"),"SETTLE",d["amount"],d["name"][:25],d["grade"],d["buyer"],flush=True)
    if len(seen)>=3: break
    time.sleep(60)
print("settles:",len(seen),"in",round((time.time()-t0)/60),"min")
