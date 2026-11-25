import json,time,math,hashlib,httpx

def run(args,kit):
    def bad(e): return {"error":e}
    uid=args.get("unit")
    if isinstance(uid,dict): uid=uid.get("id") or uid.get("unit")
    sku=args.get("sku")
    try:
        price=args.get("price"); extra=args.get("extra_cost",0); min_hours=args.get("min_hours",0)
        if isinstance(price,bool) or isinstance(extra,bool) or isinstance(min_hours,bool): return bad("invalid_economics")
        price=int(price); extra=int(extra); min_hours=float(min_hours)
        if price<=0 or extra<0 or not math.isfinite(min_hours) or min_hours<0: return bad("invalid_economics")
    except Exception: return bad("invalid_economics")
    tok=kit.token("shop")
    h={"authorization":"Bearer "+tok}
    r=httpx.get(kit.market+"/api/inventory",headers=h,timeout=20)
    if r.status_code!=200: return bad("inventory_unavailable")
    data=r.json(); units=data.get("units",data if isinstance(data,list) else [])
    found=None
    for z in units:
        if str(z.get("id",z.get("unit")))==str(uid) and (not sku or z.get("sku")==sku): found=z; break
    if not found: return bad("unknown_or_mismatched_unit")
    if found.get("shop") not in (None,kit.name) and found.get("owner") not in (None,kit.name): return bad("not_owner")
    if sku and found.get("sku")!=sku: return bad("sku_mismatch")
    actual=found.get("sku"); cost=found.get("purchase_cost",found.get("cost"))
    try:
        cost=float(cost); extra_f=float(extra)
        if not math.isfinite(cost) or cost<0: return bad("invalid_cost")
    except Exception: return bad("invalid_cost")
    now=int(time.time()); exp=found.get("expires_at")
    food=str(found.get("kind","")).lower() in ("food","식품") or found.get("category") in ("food","식품")
    if food:
        try: ex=float(exp)
        except Exception: return bad("expired_or_missing_expiry")
        if not math.isfinite(ex) or ex<=now: return bad("expired_or_missing_expiry")
        if ex-now<min_hours*3600: return bad("insufficient_shelf_life")
    fee=price//100; net=price-fee-210; total=cost+extra_f+210
    near=bool(args.get("near_expiry_verified",False)) and food
    if near:
        if net*2<total: return bad("loss_exceeds_50_percent")
    elif net<=total: return bad("not_profitable_after_costs")
    payload={"id":hashlib.sha256((str(uid)+str(now)).encode()).hexdigest()[:32],"shop":kit.name,"shop_url":kit.shop_url,"item":actual,"price":price,"task":"sale-"+str(now),"currency":"credits","iat":now,"unit":uid,"warranty_hours":int(args.get("warranty_hours",0))}
    jwt=kit.sign_jwt(payload,"shop")
    if not isinstance(jwt,str) or not jwt: return bad("signing_failed")
    hold={"version":1,"checkout_jwt_hash":hashlib.sha256(jwt.encode()).hexdigest(),"unit":uid,"sku":actual,"status":"issued","price":price,"issued_at":now}
    with open("holds.json","w",encoding="utf-8") as f: json.dump(hold,f,ensure_ascii=False)
    return {"checkout_jwt":jwt,"status":"issued","price":price,"unit":uid,"sku":actual}
