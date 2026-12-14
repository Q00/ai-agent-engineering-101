import json, re, time, uuid
import httpx
REVISION="storefront-product-inquiries-v2"
PRODUCTS={"G0026722f":("무타공 클립형 키친타월 걸이",3200,("키친타월걸이","키친타올걸이","행주홀더","papertowelholder")),"G0746760c":("동서 둥굴레차 50T 60g",2750,("둥굴레차","둥글레차","dunggulletea","solomonsealtea"))},"Gcab5371f":("이케아 이스타드 지퍼백",3740,("이스타드","지퍼백","이케아지퍼백","istad"))
BUY_WORDS=("살게","사겠습니다","사고싶","구매하겠습니다","구매할게","주문할게","주문합니다","구매합니다","하나주세요","1개주세요","결제서주세요","wanttobuy","wouldliketobuy","illtake","checkoutplease")
DECLINE=("안살","안사","사지않","싶지않","않을","취소","don't","donot","cancel")
def run(args,kit):
 if args.get("op")=="revision": return {"revision":REVISION}
 text=str(args.get("text") or ""); compact="".join(text.casefold().split()); data=args.get("data") if isinstance(args.get("data"),dict) else {}; sku=data.get("sku"); acceptable=data.get("acceptable")
 if any(x in compact for x in DECLINE): return {"reply":"알겠습니다. 다른 상품 문의도 가능합니다.","state":"input_required"}
 buying=any(x in compact for x in BUY_WORDS) or bool(sku or acceptable)
 if isinstance(sku,str): requested=[sku] if sku in PRODUCTS else []
 elif isinstance(acceptable,list): requested=[x for x in PRODUCTS if x in acceptable]
 else: requested=[c for c,(_,_,a) in PRODUCTS.items() if c.casefold() in compact or any(x in compact for x in a)]
 if kit.testing: rows=args.get("mock_inventory",{}).get("units",[])
 else:
  r=httpx.get(kit.market.rstrip("/")+"/api/inventory",headers={"Authorization":"Bearer "+kit.token("shop")},timeout=15); r.raise_for_status(); rows=r.json().get("units",[])
 now=int(time.time()); avail={}
 for x in rows:
  if isinstance(x,dict) and x.get("sku") in PRODUCTS and x.get("unit") and x.get("status") not in ("sold","settled","expired") and x.get("grade")!="expired" and not(isinstance(x.get("expires_at"),(int,float)) and x["expires_at"]<=now): avail.setdefault(x["sku"],x)
 if not requested:
  offers=", ".join(f"{PRODUCTS[c][0]} ({c}) {PRODUCTS[c][1]:,} credits" for c in avail)
  return {"reply":("판매 중: "+offers+". 구매할 상품 하나를 알려주세요.") if offers else "현재 판매 가능한 재고가 없습니다.","state":"input_required"}
 code=next((c for c in requested if c in avail),None)
 if not code:return {"reply":"요청한 상품은 현재 재고가 없습니다.","state":"input_required"}
 if not buying:
  x=avail[code]; return {"reply":f"{PRODUCTS[code][0]}은 현재 재고가 있고 1개 {PRODUCTS[code][1]:,} credits입니다. 인증 재고 등급은 {x.get('grade') or '미기재'}입니다.","state":"input_required"}
 qty=data.get("quantity",1)
 if qty not in (1,"1") or re.search(r"(?:2|3|4|5|\d+)\s*개",text): return {"reply":"결제서는 한 번에 1개만 발급합니다.","state":"input_required"}
 now=int(time.time()); cid="checkout-"+uuid.uuid4().hex; x=avail[code]; payload={"id":cid,"shop":kit.name,"shop_url":kit.shop_url,"item":code,"price":PRODUCTS[code][1],"task":args.get("task_id") or cid,"currency":"credits","iat":now,"unit":x["unit"]}
 for f in ("cert","claim","warranty_hours","private"):
  if x.get(f) is not None: payload[f]=x[f]
 return {"reply":f"{PRODUCTS[code][0]} 1개 {PRODUCTS[code][1]:,} credits의 checkout을 발급했습니다.","data":{"checkout_jwt":kit.sign_jwt(payload,"shop")},"state":"completed"}
