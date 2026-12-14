import httpx, statistics

def get(base, path):
    r = httpx.get(base + path, timeout=15)
    try: body = r.json()
    except Exception: body = {"raw": r.text}
    if r.status_code >= 400:
        return {"error": {"status": r.status_code, "path": path, "body": body}}
    return body

def rows(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ("sales","items","data","results","ledger","entries","records"):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def val(x, keys):
    if not isinstance(x, dict): return None
    for k in keys:
        if k in x and x[k] is not None: return x[k]
    return None

def run(args, kit):
    base = kit.market.rstrip('/')
    paths = {"ledger":"/api/ledger?after=-500", "catalog":"/api/catalog", "demand":"/api/demand", "supply_prices":"/api/supply-prices"}
    raw = {k:get(base,p) for k,p in paths.items()}
    errors = {k:v["error"] for k,v in raw.items() if isinstance(v,dict) and "error" in v}
    if errors: return {"errors":errors}
    catalog = rows(raw["catalog"])
    costs = {}
    for p in catalog + rows(raw["supply_prices"]):
        sku=val(p,["sku","product_sku","productSku","id"]); grade=val(p,["grade","quality"]); cost=val(p,["cost","unit_cost","unitCost","price","wholesale_price"])
        if sku is not None and grade is not None and isinstance(cost,(int,float)): costs[(str(sku),str(grade))]=cost
    groups={}
    for s in rows(raw["ledger"]):
        status=str(val(s,["status","state","settlement_status","settlementStatus"]) or '').lower()
        typ=str(val(s,["type","event","kind","action"]) or '').lower()
        if status and status not in ("settled","completed","complete","success","succeeded","paid"): continue
        if any(x in typ for x in ("sealed","seal")): continue
        sku=val(s,["sku","product_sku","productSku"]); grade=val(s,["grade","quality"]); price=val(s,["price","sale_price","selling_price","amount","total"])
        name=str(val(s,["product","product_name","productName","name"]) or '').lower()
        if sku is None or grade is None or not isinstance(price,(int,float)): continue
        if "water" in name or "생수" in name or str(sku).lower() in ("water","bottled_water","생수"): continue
        key=(str(sku),str(grade)); groups.setdefault(key,[]).append(price)
    out=[]
    for (sku,grade), prices in sorted(groups.items(), key=lambda z:(-len(z[1]),z[0])):
        d={"sku":sku,"grade":grade,"sales_count":len(prices),"median_selling_price":statistics.median(prices),"selling_prices":prices}
        if (sku,grade) in costs:
            d["known_cost"]=costs[(sku,grade)]; d["estimated_profit_per_sale"]=statistics.median(prices)-costs[(sku,grade)]
        out.append(d)
    return {"products":out,"source_rows":len(rows(raw["ledger"])),"demand":raw["demand"]}
