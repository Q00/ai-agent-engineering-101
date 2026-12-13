import httpx, json, os, time

def body(r):
    try: return r.json()
    except Exception: return {"raw": r.text}

def get(c, u, token):
    return c.get(u, headers={"authorization":"Bearer "+token})

def fail(stage, r):
    return {"ok":False,"stage":stage,"status":r.status_code,"body":body(r)}

def run(args, kit):
    qty=int(args.get("qty",1)); live=bool(args.get("live",False)); sale=args.get("expected_sale_price")
    if qty<1 or qty>20: return {"ok":False,"error":"수량은 1~20이어야 합니다."}
    if sale is None: return {"ok":False,"error":"expected_sale_price가 필요합니다."}
    try: sale=float(sale)
    except: return {"ok":False,"error":"expected_sale_price가 올바르지 않습니다."}
    auth=args.get("owner_authorization")
    if live and not isinstance(auth,dict): return {"ok":False,"error":"검증 가능한 owner_authorization이 필요합니다."}
    token=kit.token("shop"); base=kit.market; sku_list=args.get("skus") or []
    state_path="purchase_attempts.json"
    try:
        with open(state_path,"r",encoding="utf-8") as f: attempts=json.load(f)
    except: attempts={}
    with httpx.Client(timeout=25) as c:
        rr=get(c,base+"/api/restock",token)
        if rr.status_code==429: return {"ok":False,"stage":"restock","error":"rate_limited"}
        if rr.status_code!=200: return fail("restock",rr)
        rest=body(rr)
        if not rest.get("open"): return {"ok":False,"stage":"restock","open":False,"restock":rest}
        dr=get(c,base+"/api/demand",token); demand=body(dr) if dr.status_code==200 else {}
        ir=get(c,base+"/api/inventory",token)
        inv=body(ir) if ir.status_code==200 else {}
        units=inv.get("units",[]) if isinstance(inv,dict) else []
        existing=sum(float(u.get("cost",u.get("total_cost",0)) or 0) for u in units)
        pr=get(c,base+"/api/supply-prices",token); prices=body(pr) if pr.status_code==200 else {}
        if not sku_list:
            d=demand.get("demand",demand) if isinstance(demand,dict) else {}
            sku_list=[k for k,v in (d.items() if isinstance(d,dict) else []) if "water" not in k.lower() and "물" not in str(v).lower()]
        if not sku_list: return {"ok":False,"error":"비물 수요 SKU가 없습니다."}
        sku=sku_list[0]
        if "water" in sku.lower() or "물" in sku.lower(): return {"ok":False,"error":"물 구매 금지"}
        q=c.post(base+"/api/supply",headers={"authorization":"Bearer "+token},json={"sku":sku,"qty":qty})
        if q.status_code==429: return {"ok":False,"stage":"quote","error":"rate_limited"}
        if q.status_code not in (200,402): return fail("quote",q)
        quote=body(q); total=quote.get("total",quote.get("amount")); qid=quote.get("quote_id",quote.get("quoteId"))
        if total is None or not qid: return {"ok":False,"stage":"quote","error":"quote_id 또는 amount 누락","quote":quote}
        total=float(total)
        expiry=quote.get("expires_at",quote.get("valid_until"))
        if expiry is not None and float(expiry)<time.time(): return {"ok":False,"error":"견적 만료","quote":quote}
        if existing+total>50000: return {"ok":False,"error":"기존 재고 포함 예산 초과","existing_cost":existing,"total":total}
        net=sale*qty-total
        roi=net/total if total else -1
        if roi<.10: return {"ok":False,"error":"수수료 반영 순 ROI 10% 미만","roi":roi,"total":total}
        result={"ok":True,"mode":"quote-only","sku":sku,"qty":qty,"total":total,"existing_cost":existing,"net_profit":net,"roi":roi,"quote":quote,"restock":rest,"payment_sent":False}
        if not live: return result
        if auth.get("sku")!=sku or auth.get("qty")!=qty or not auth.get("signature") or auth.get("expires_at",0)<time.time(): return {"ok":False,"error":"owner_authorization 검증 실패"}
        key=str(qid)+":"+sku+":"+str(qty)
        if key in attempts: return {"ok":False,"error":"중복 구매 시도","attempt":attempts[key]}
        attempts[key]={"sku":sku,"qty":qty,"quote_id":qid,"created_at":time.time()}
        with open(state_path,"w",encoding="utf-8") as f: json.dump(attempts,f)
        payto=quote.get("payment_address",quote.get("pay_to")); amount=int(quote.get("payment_wei",quote.get("amount_wei",0)))
        if not payto or amount<=0: return {"ok":False,"error":"결제 주소 또는 금액 검증 실패"}
        tx=kit.pay(payto,amount,quote.get("data","0x"),role="shop")
        conf=c.post(base+"/api/supply/confirm",headers={"authorization":"Bearer "+token},json={"quote_id":qid,"tx_hash":tx})
        if conf.status_code!=200: return {"ok":False,"stage":"confirm","status":conf.status_code,"body":body(conf),"tx_hash":tx}
        cb=body(conf)
        if not cb.get("confirmed") or not cb.get("inventory"): return {"ok":False,"stage":"inventory","confirmation":cb,"tx_hash":tx}
        result.update({"mode":"live","payment_sent":True,"tx_hash":tx,"confirmation":cb}); return result
