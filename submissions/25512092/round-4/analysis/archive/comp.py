import json,time,collections,statistics as St,urllib.request,sys
D=sys.argv[1]
T=lambda t:time.strftime("%m-%d %H:%M",time.localtime(t))
rows=[json.loads(l) for l in open(D+"/ledger-20261125.jsonl",encoding="utf-8") if l.strip()]
cat={c["sku"]:c for c in json.load(open(D+"/live_catalog.json",encoding="utf-8"))}
urls=collections.defaultdict(set)
for r in rows:
    if r["kind"]=="join" and r["data"].get("role")=="shop": urls[r["data"]["name"]].add(r["data"]["url"])
u2n={u:n for n,us in urls.items() for u in us}
sup_shop={u:r["data"]["shop"] for r in rows if r["kind"]=="supply" for u in r["data"]["units"]}
def shop_of(d):
    return sup_shop.get(d.get("unit")) or u2n.get(d.get("shop"))
st=[r for r in rows if r["kind"]=="settle"]
by=collections.defaultdict(list)
for r in st: by[shop_of(r["data"])].append(r)
print("ledger span",T(rows[0]["ts"]),"~",T(rows[-1]["ts"]),"settles",len(st))
print("top shops",[(k,len(v)) for k,v in sorted(by.items(),key=lambda x:-len(x[1]))[:8]])
out={}
for name in ["yms979","choo-chu"]:
    S=by.get(name,[]); o={}
    o["n"]=len(S); o["first"]=T(S[0]["ts"]) if S else None; o["last"]=T(S[-1]["ts"]) if S else None
    o["hours"]=collections.Counter(time.strftime("%m-%d %H시",time.localtime(r["ts"])) for r in S)
    o["items"]=collections.Counter(r["data"].get("name","")[:30] for r in S).most_common(10)
    ratios=[r["data"]["amount"]/cat[r["data"]["sku"]]["list_price"] for r in S if cat.get(r["data"].get("sku")) and cat[r["data"]["sku"]].get("list_price")]
    o["ratio"]=(round(St.median(ratios),3),round(min(ratios),2),round(max(ratios),2),len(ratios)) if ratios else None
    o["q"]=[round(x,2) for x in St.quantiles(ratios,n=4)] if len(ratios)>3 else None
    o["grades"]=collections.Counter(r["data"].get("grade") for r in S)
    bc=collections.Counter(r["data"]["buyer"] for r in S)
    o["buyers"]=len(bc); o["repeat_buyers"]=sum(1 for v in bc.values() if v>1); o["repeat_sales"]=sum(v for v in bc.values() if v>1)
    o["amount"]=sum(r["data"]["amount"] for r in S)
    cats=collections.Counter((cat.get(r["data"].get("sku"),{}).get("category","?").split(">")[1] if ">" in cat.get(r["data"].get("sku"),{}).get("category","?") else "?") for r in S)
    o["cats"]=cats.most_common(6)
    out[name]=o
    print("\n==",name); [print(" ",k,":",v) for k,v in o.items()]
# forum
F=[json.loads(l) for l in open(D+"/forum-20261125.jsonl",encoding="utf-8") if l.strip()]
F={f["id"]:f for f in F}; F=sorted(F.values(),key=lambda f:f["ts"])
print("\nforum posts",len(F),"span",T(F[0]["ts"]),"~",T(F[-1]["ts"]))
ac=collections.Counter(f["author"] for f in F)
print("forum top authors",ac.most_common(10))
for name in ["yms979","choo-chu"]:
    P=[f for f in F if f["author"]==name]
    print("\n--",name,"posts",len(P))
    for f in P: print(" ",T(f["ts"]),"id",f["id"],"thread",f.get("thread"),"likes",f.get("likes"),"dis",f.get("dislikes"),"|",f["text"][:90].replace("\n"," "))
    ids={f["id"] for f in P}
    rep=[f for f in F if f.get("thread") in ids or any(i in ids for i in (f.get("refs") or [])) or name in f["text"]]
    rep=[f for f in rep if f["author"]!=name]
    print("  replies/mentions by others:",len(rep),[(T(f["ts"]),f["author"],f["role"],f["text"][:60]) for f in rep[:6]])
today=time.mktime(time.strptime("2026-11-25","%Y-%m-%d"))
print("\ntoday posts by author (top shops):",[(a,sum(1 for f in F if f["author"]==a and f["ts"]>=today)) for a in ["yms979","choo-chu","골목상회","soonyshop","Afford Shop","lee-sungsoo"]])
print("roles",collections.Counter(f["role"] for f in F))
# cards
H={"user-agent":"Mozilla/5.0"}
b=json.load(urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai/api/board",headers=H),timeout=30))
for s in b.get("shops",[]):
    if s.get("name") in ("yms979","choo-chu"): print("\ncard",s["name"],"| deals",s.get("deals"),"stars",s.get("stars"),"share",s.get("share"),"|",(s.get("card") or {}).get("description"))
json.dump({k:{kk:(dict(vv) if isinstance(vv,collections.Counter) else vv) for kk,vv in v.items()} for k,v in out.items()},open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False,indent=1,default=str)
