import httpx

def body(r):
    try:
        return r.json()
    except Exception:
        return {"ok":False,"status":r.status_code,"text":r.text}

def run(args, kit):
    sku=args["sku"]
    qty=int(args["qty"])
    if qty<1:
        return {"ok":False,"error":"qty must be positive"}
    headers={"authorization":"Bearer "+kit.token("shop"),"content-type":"application/json"}
    url=kit.market+"/api/supply"
    r=httpx.post(url,headers=headers,json={"sku":sku,"qty":qty},timeout=30)
    if r.status_code!=402:
        return body(r)
    q=body(r)
    pay=q.get("pay",{})
    if not pay.get("to") or "wei" not in pay:
        return {"ok":False,"error":"invalid quote","quote":q}
    total=int(pay["wei"])
    credit_wei=int(q.get("credit_wei",1000000000000000))
    expected=q.get("total")
    if expected is not None and total!=int(expected)*credit_wei:
        return {"ok":False,"error":"quote mismatch","quote":q}
    tx=kit.pay(pay["to"],total,pay.get("data","0x"),role="shop")
    r2=httpx.post(url,headers=headers,json={"quote":q,"tx_hash":tx},timeout=60)
    return body(r2)
