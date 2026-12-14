import base64,hashlib,json,re,time,uuid,httpx
REVISION='storefront-product-inquiries-v4'
PRODUCTS={'G0026722f':('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더','papertowelholder')),'G0746760c':('동서 둥굴레차 50T 60g',2750,('둥굴레차','둥글레차','dunggulletea','solomonsealtea')),'Gcab5371f':('이케아 이스타드 지퍼백',3740,('이스타드','지퍼백','이케아지퍼백','istad'))}
BUY=('살게','사겠습니다','사고싶','구매하겠습니다','구매할게','주문할게','주문합니다','구매합니다','하나주세요','1개주세요','결제서주세요','wanttobuy','wouldliketobuy','illtake','checkoutplease')
DECL=('안살','안사','사지않','싶지않','않을','취소',"don't",'donot','cancel')
REQ=re.compile(r'구매하고싶|주문하고싶|결제하고싶|구매부탁|주문부탁|구매해주세요|주문해주세요|구매가능할까요|\\b(?:buy|order)\\s+(?:one|1)\\b',re.I)
def run(a,k):
 if a.get('op')=='revision': return {'revision':REVISION}
 text=str(a.get('text') or ''); low=''.join(text.casefold().split()); d=a.get('data') if isinstance(a.get('data'),dict) else {}; sku=d.get('sku')
 if any(x in low for x in DECL): return {'reply':'알겠습니다. 다른 상품 문의도 가능합니다.','state':'input_required'}
 req=[sku] if isinstance(sku,str) and sku in PRODUCTS else [c for c,(_,_,als) in PRODUCTS.items() if c.casefold() in low or any(x in low for x in als)]
 purchase=bool(REQ.search(low) or any(x in low for x in BUY) or 'checkout' in low or '체크아웃' in low or '결제서' in low)
 qs=[]; m=re.search(r'(-?\\d+(?:\\.\\d+)?)\\s*(?:개|units?\\b)',text,re.I)
 if m: qs.append(m.group(1))
 if purchase and any(q!='1' for q in qs): return {'reply':'결제서는 한 번에 1개만 발급합니다.','state':'input_required'}
 units=(a.get('mock_inventory') or {}).get('units',[]) if k.testing else httpx.get(k.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
 now=int(time.time()); av={r.get('sku'):r for r in units if isinstance(r,dict) and r.get('sku') in PRODUCTS and r.get('unit') and r.get('status') not in ('sold','settled','expired') and (r.get('expires_at') is None or r.get('expires_at')>now)}
 if not req: return {'reply':'판매 중: '+', '.join(f'{PRODUCTS[c][0]} ({c}) {PRODUCTS[c][1]:,} credits' for c in av)+'. 구매할 상품 하나를 알려주세요.','state':'input_required'}
 code=next((c for c in req if c in av),None)
 if not code:return {'reply':'요청한 상품은 현재 재고가 없습니다.','state':'input_required'}
 name,price,_=PRODUCTS[code]; row=av[code]
 if not purchase:return {'reply':f'{name}은 현재 재고가 있고 1개 {price:,} credits입니다.','state':'input_required'}
 p={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':code,'price':price,'task':a.get('task_id'),'currency':'credits','iat':int(time.time()),'unit':row['unit']}
 token=k.sign_jwt(p,'shop'); return {'reply':f'{name} 1개 {price:,} credits의 checkout을 발급했습니다.','data':{'checkout_jwt':token},'state':'completed'}
