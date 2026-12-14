import httpx
from datetime import datetime, timezone

def run(args, kit):
    if kit.testing:
        return {"status":"ok", "clearance":None}
    headers={"authorization":"Bearer "+kit.token("shop")}
    rows=[]
    for path in ("/api/shop/inventory","/api/inventory"):
        try:
            r=httpx.get(kit.market+path,headers=headers,timeout=10)
            if r.status_code==200:
                d=r.json()
                rows=d if isinstance(d,list) else d.get("items",d.get("inventory",[]))
                if rows: break
        except Exception:
            continue
    now=datetime.now(timezone.utc)
    found=[]
    for x in rows:
        try:
            if x.get("reserved") or x.get("status")=="reserved": continue
            raw=x.get("expires_at") or x.get("expiry") or x.get("expires")
            if not raw: continue
            end=datetime.fromisoformat(str(raw).replace("Z","+00:00"))
            hours=(end-now).total_seconds()/3600
            if 0<hours<12 and x.get("category","food") not in ("nonfood","service"):
                found.append((end,x,hours))
        except Exception:
            pass
    if not found:
        return {"status":"ok","clearance":None}
    _,x,h=min(found,key=lambda z:z[0])
    return {"status":"ok","clearance":{"name":x.get("name") or x.get("product_name"),"quantity":x.get("quantity",x.get("qty",0)),"hours_remaining":round(h,2),"clearance_price":x.get("clearance_price",x.get("sale_price",x.get("price")))}}
