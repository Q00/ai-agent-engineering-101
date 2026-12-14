import json
import re
import time
import uuid
import httpx
REVISION = "storefront-two-products-a2a-log"
ATTEMPT_LOG = "logs/sales-attempts.jsonl"
PRODUCTS = {
    "G0026722f": ("무타공 클립형 키친타월 걸이", 3200, ("키친타월걸이", "키친타올걸이", "행주홀더", "papertowelholder")),
    "G0746760c": ("동서 둥굴레차 50T 60g", 2750, ("둥굴레차", "둥글레차", "dunggulletea", "solomonsealtea")),
}
BUY_WORDS = ("사고싶", "살게", "사겠습니다", "구매", "주문", "결제", "주세요", "wanttobuy", "wouldliketobuy", "illtake")
DECLINE = ("사지않", "사고싶지않", "안살", "구매안", "구매하지않", "주문하지않", "don'twanttobuy")
def record_event(args, kit, attempt_id, event, **details):
    if attempt_id is None: return
    row = {"ts": int(time.time()), "event": event, "task_id": args["task_id"], "attempt_id": attempt_id, "claimed_from": (args.get("claimed_from")[:60] if isinstance(args.get("claimed_from"), str) else None), **details}
    if kit.testing:
        if isinstance(args.get("mock_events"), list): args["mock_events"].append(row)
        return
    try:
        with open(ATTEMPT_LOG, "ab", buffering=0) as f: f.write((json.dumps(row, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
    except OSError: pass
def run(args, kit):
    if args.get("op") == "revision": return {"revision": REVISION}
    task_id=args.get("task_id"); aid=uuid.uuid4().hex if isinstance(task_id,str) and task_id else None
    record_event(args,kit,aid,"inquiry_received")
    data=args.get("data") if isinstance(args.get("data"),dict) else {}; text=str(args.get("text") or ""); compact="".join(text.casefold().split())
    sku=data.get("sku"); acceptable=data.get("acceptable"); buying=any(w in compact for w in BUY_WORDS) and not any(w in compact for w in DECLINE)
    if isinstance(sku,str) and sku: requested=[sku] if sku in PRODUCTS else []
    elif isinstance(acceptable,list): requested=[c for c in PRODUCTS if c in acceptable]
    else: requested=[c for c,(_,_,aliases) in PRODUCTS.items() if c.casefold() in compact or (buying and any(a in compact for a in aliases))]
    purchase=bool(requested or buying or sku or isinstance(acceptable,list))
    if purchase: record_event(args,kit,aid,"purchase_requested",candidate_skus=requested)
    count=re.search(r"(?<![a-zA-Z0-9])(\d+)\s*(?:개|units?\b)",text,re.I)
    if data.get("quantity",count.group(1) if count else 1) not in (1,"1"):
        if purchase: record_event(args,kit,aid,"checkout_failed",reason="unsupported_quantity")
        return {"reply":"checkout은 한 번에 1개만 발급합니다.","state":"input_required"}
    if kit.testing: inventory=args["mock_inventory"]
    else:
        r=httpx.get(kit.market.rstrip("/")+"/api/inventory",headers={"Authorization":"Bearer "+kit.token("shop")},timeout=15); r.raise_for_status(); inventory=r.json()
    rows=inventory.get("units") if isinstance(inventory,dict) else None
    if not isinstance(rows,list): raise ValueError("Inventory response has no units array")
    now=int(time.time()); available={}
    for row in rows:
        if not isinstance(row,dict): continue
        code,unit,expiry=row.get("sku"),row.get("unit"),row.get("expires_at")
        if isinstance(code,str) and code in PRODUCTS and isinstance(unit,str) and unit and row.get("grade")!="expired" and row.get("status") not in ("sold","settled","expired") and not (isinstance(expiry,(int,float)) and expiry<=now): available.setdefault(code,row)
    offers=[f"{PRODUCTS[c][0]} ({c}) {PRODUCTS[c][1]:,} credits" for c in available]
    if not requested:
        if purchase: record_event(args,kit,aid,"checkout_failed",reason="product_not_identified")
        return {"reply":("판매 중: "+", ".join(offers)+". 구매할 상품 하나를 알려주세요.") if offers else "현재 판매 가능한 재고가 없습니다.","state":"input_required"}
    code=next((c for c in requested if c in available),None)
    if code is None:
        record_event(args,kit,aid,"checkout_failed",reason="out_of_stock",candidate_skus=requested); return {"reply":"요청한 상품은 현재 재고가 없습니다.","state":"input_required"}
    name,price,_=PRODUCTS[code]; checkout_id="checkout-"+uuid.uuid4().hex; row=available[code]
    payload={"id":checkout_id,"shop":kit.name,"shop_url":kit.shop_url,"item":code,"price":price,"task":args.get("task_id") or checkout_id,"currency":"credits","iat":now,"unit":row["unit"]}
    for f in ("cert","claim","warranty_hours","private"):
        if row.get(f) is not None: payload[f]=row[f]
    jwt=kit.sign_jwt(payload,"shop"); record_event(args,kit,aid,"checkout_issued",sku=code,price=price,checkout_id=checkout_id)
    return {"reply":f"{name} 1개 {price:,} credits의 checkout을 발급했습니다.","data":{"checkout_jwt":jwt},"state":"completed"}
