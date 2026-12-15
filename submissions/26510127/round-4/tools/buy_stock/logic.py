import httpx

def body(r):
    try: return r.json()
    except Exception: return {"ok":False,"status":r.status_code,"text":r.text}

def run(args, kit):
    sku=args["sku"]; qty=int(args["qty"])
    if qty<1: return {"ok":False,"error":"qty must be positive"}
    h={"authorization":"Bearer "+kit.token("shop"),"content-type":"application/json"}
    u=kit.market+"/api/supply"
    r=httpx.post(u,headers=h,json={"sku":sku,"qty":qty},timeout=30)
    if r.status_code!=402: return body(r)
    q=body(r); p=q.get("pay",{})
    if not p.get("to") or "wei" not in p: return {"ok":False,"error":"invalid quote","quote":q}
    tx=kit.pay(p["to"],int(p["wei"]),p.get("data","0x"),role="shop")
    quote=q.get("quote",q)
    r2=httpx.post(u,headers=h,json={"quote":quote,"tx_hash":tx},timeout=60)
    return body(r2)
