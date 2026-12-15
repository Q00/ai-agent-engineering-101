import json, os, time, hashlib
import httpx

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def fail(reason):
    return {"state":"rejected","reason":reason}

def run(args, kit):
    if not isinstance(args, dict): return fail("invalid_args")
    order=args.get("order")
    sku=args.get("sku")
    price=args.get("price")
    unit=args.get("unit")
    if not isinstance(order, dict) or not isinstance(sku,str) or not isinstance(unit,str) or not isinstance(price,int) or price<0:
        return fail("invalid_fields")
    path="checkout_state.json"
    if os.path.exists(path):
        try:
            with open(path,encoding="utf-8") as f: state=json.load(f)
            if not isinstance(state,dict) or state.get("schema")!="checkout-state-v1" or not isinstance(state.get("reservations"),dict): return fail("corrupt_state")
        except Exception: return fail("corrupt_state")
    else: state={"schema":"checkout-state-v1","reservations":{},"issued":{}}
    # authenticated inventory endpoint; reject any unrecognized response shape
    try:
        r=httpx.get(kit.market+"/api/shop/inventory",headers={"authorization":"Bearer "+kit.token("shop")},timeout=10)
        if r.status_code!=200: return fail("inventory_unavailable")
        inv=r.json()
    except Exception: return fail("inventory_unavailable")
    units=inv.get("units") if isinstance(inv,dict) else None
    if not isinstance(units,list): return fail("inventory_schema_unknown")
    found=None
    for u in units:
        if isinstance(u,dict) and u.get("unit")==unit and u.get("sku")==sku: found=u; break
    if found is None: return fail("unit_not_available")
    if found.get("stock",1)==0 or found.get("reserved",False): return fail("unit_unavailable")
    if found.get("grade") not in ("A","B","C"): return fail("missing_grade")
    if found.get("price")!=price: return fail("price_mismatch")
    key=hashlib.sha256(canon(order).encode()).hexdigest()
    if key in state["reservations"] or unit in state["issued"]: return fail("duplicate_authority")
    now=int(time.time())
    task="checkout-"+hashlib.sha256((key+unit).encode()).hexdigest()[:32]
    payload={"id":key,"shop":kit.name,"shop_url":kit.shop_url,"item":sku,"price":price,"task":task,"currency":"credits","iat":now,"unit":unit,"claim":found.get("grade"),"warranty_hours":0}
    if args.get("private") is True: payload["private"]=True
    jwt=kit.sign_jwt(payload,"shop")
    state["reservations"][key]={"order":order,"unit":unit,"sku":sku,"price":price,"issued_at":now,"checkout_jwt":jwt}
    state["issued"][unit]=key
    tmp=path+".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(state,f,ensure_ascii=False,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
    return {"state":"completed","data":{"checkout_jwt":jwt,"checkout_hash":__import__('base64').urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')},"reservation":{"unit":unit,"sku":sku,"price":price}}
