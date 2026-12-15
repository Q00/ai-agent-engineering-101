import json, os, time, hashlib, base64
import httpx

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def fail(reason):
    return {"state":"rejected", "reason":reason}

def load_state(path):
    if not os.path.exists(path):
        return {"schema":"checkout-state-v2", "reservations":{}, "issued":{}}
    try:
        with open(path, encoding="utf-8") as f: s=json.load(f)
        if not isinstance(s,dict) or s.get("schema") not in ("checkout-state-v1","checkout-state-v2") or not isinstance(s.get("reservations"),dict) or not isinstance(s.get("issued",{}),dict):
            return None
        s.setdefault("issued",{})
        return s
    except Exception:
        return None

def persist(path, state):
    tmp=path+".tmp"
    with open(tmp,"w",encoding="utf-8") as f:
        json.dump(state,f,ensure_ascii=False,sort_keys=True,separators=(',',':'))
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

def run(args, kit):
    if not isinstance(args,dict): return fail("invalid_args")
    order,sku,price,unit=args.get("order"),args.get("sku"),args.get("price"),args.get("unit")
    if not isinstance(order,dict) or not isinstance(sku,str) or not isinstance(unit,str) or not isinstance(price,int) or price<0: return fail("invalid_fields")
    path="checkout_state.json"; state=load_state(path)
    if state is None: return fail("corrupt_state")
    key=hashlib.sha256(canon(order).encode()).hexdigest()
    if key in state["reservations"] or unit in state["issued"]: return fail("duplicate_authority")
    try:
        r=httpx.get(kit.market+"/api/shop/inventory",headers={"authorization":"Bearer "+kit.token("shop")},timeout=10)
        if r.status_code!=200: return fail("inventory_unavailable")
        inv=r.json(); units=inv.get("units") if isinstance(inv,dict) else None
        if not isinstance(units,list): return fail("inventory_schema_unknown")
    except Exception: return fail("inventory_unavailable")
    found=next((u for u in units if isinstance(u,dict) and u.get("unit")==unit and u.get("sku")==sku),None)
    if found is None: return fail("unit_not_available")
    if found.get("stock",1)==0 or found.get("reserved",False): return fail("unit_unavailable")
    if found.get("grade") not in ("A","B","C"): return fail("missing_grade")
    if found.get("price")!=price: return fail("price_mismatch")
    now=int(time.time()); task="checkout-"+hashlib.sha256((key+unit).encode()).hexdigest()[:32]
    rec={"status":"intent","order":order,"unit":unit,"sku":sku,"price":price,"created_at":now,"task":task}
    state["reservations"][key]=rec
    persist(path,state)
    payload={"id":key,"shop":kit.name,"shop_url":kit.shop_url,"item":sku,"price":price,"task":task,"currency":"credits","iat":now,"unit":unit,"claim":found.get("grade"),"warranty_hours":args.get("warranty_hours",0)}
    if args.get("private") is True: payload["private"]=True
    try: jwt=kit.sign_jwt(payload,"shop")
    except Exception: return fail("sign_failed")
    state["reservations"][key].update({"status":"issued","checkout_jwt":jwt})
    state["issued"][unit]=key
    persist(path,state)
    return {"state":"completed","data":{"checkout_jwt":jwt,"checkout_hash":base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')},"reservation":{"unit":unit,"sku":sku,"price":price}}
