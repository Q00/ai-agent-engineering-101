import httpx,json,os,time

def bj(r):
    try:return r.json()
    except:return {"raw":r.text}

def run(args,kit):
    qty=int(args.get("qty",1)); live=bool(args.get("live",False)); sale=args.get("expected_sale_price")
    if qty<1 or qty>20:return {"ok":False,"error":"수량은 1~20이어야 합니다."}
    if sale is None:return {"ok":False,"error":"expected_sale_price가 필요합니다."}
    try:sale=float(sale)
    except:return {"ok":False,"error":"expected_sale_price가 올바르지 않습니다."}
    if live and not isinstance(args.get("owner_authorization"),dict):return {"ok":False,"error":"검증 가능한 owner_authorization이 필요합니다."}
    tok=kit.token("shop"); base=kit.market; skus=args.get("skus") or []
    with httpx.Client(timeout=25) as c:
        h={"authorization":"Bearer "+tok}; rr=c.get(base+"/api/restock",headers=h)
        if rr.status_code!=200:return {"ok":False,"stage":"restock","status":rr.status_code,"body":bj(rr)}
        rest=bj(rr)
        if not rest.get("open"):return {"ok":False,"stage":"restock","open":False,"restock":rest}
        ir=c.get(base+"/api/inventory",headers=h); ib=bj(ir) if ir.status_code==200 else {}
        units=ib.get("units",[]) if isinstance(ib,dict) else []
        existing=sum(float(x.get("cost",x.get("total_cost",0)) or 0) for x in units)
        if not skus:return {"ok":False,"error":"SKU가 필요합니다."}
        sku=skus[0]
        if "water" in sku.lower() or "물" in sku.lower():return {"ok":False,"error":"물 구매 금지"}
        q=c.post(base+"/api/supply",headers=h,json={"sku":sku,"qty":qty})
        if q.status_code not in (200,402):return {"ok":False,"stage":"quote","status":q.status_code,"body":bj(q)}
        quote=bj(q); qid=quote.get("quote",quote.get("quote_id",quote.get("quoteId"))); total=quote.get("total",quote.get("amount"))
        if qid is None or total is None:return {"ok":False,"stage":"quote","error":"quote 또는 total 누락","quote":quote}
        total=float(total); exp=quote.get("expires_at",quote.get("valid_until"))
        if exp is not None and float(exp)<time.time():return {"ok":False,"error":"견적 만료","quote":quote}
        if existing+total>50000:return {"ok":False,"error":"기존 재고 포함 예산 초과","existing_cost":existing,"total":total}
        roi=(sale*qty-total)/total if total else -1
        if roi<.10:return {"ok":False,"error":"순 ROI 10% 미만","roi":roi,"total":total}
        out={"ok":True,"mode":"quote-only","sku":sku,"qty":qty,"total":total,"existing_cost":existing,"roi":roi,"quote":quote,"restock":rest,"payment_sent":False}
        if not live:return out
        auth=args["owner_authorization"]
        if auth.get("sku")!=sku or auth.get("qty")!=qty or not auth.get("signature") or float(auth.get("expires_at",0))<time.time():return {"ok":False,"error":"owner_authorization 검증 실패"}
        path="purchase_attempts.json"
        try:attempts=json.load(open(path,encoding="utf-8"))
        except:attempts={}
        key=str(qid)+":"+sku+":"+str(qty)
        if key in attempts:return {"ok":False,"error":"중복 구매 시도","attempt":attempts[key]}
        attempts[key]={"sku":sku,"qty":qty,"quote":qid,"created_at":time.time()}; json.dump(attempts,open(path,"w",encoding="utf-8"))
        pay=quote.get("pay",{}); to=pay.get("to"); wei=int(pay.get("wei",0))
        if not to or wei<=0:return {"ok":False,"error":"결제 정보 검증 실패"}
        tx=kit.pay(to,wei,pay.get("data","0x"),role="shop")
        conf=c.post(base+"/api/supply/confirm",headers=h,json={"quote":qid,"tx_hash":tx})
        out.update({"mode":"live","payment_sent":True,"tx_hash":tx,"confirmation":bj(conf)}); return out
