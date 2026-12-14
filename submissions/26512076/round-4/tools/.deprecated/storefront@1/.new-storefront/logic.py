import time
import httpx
REVISION='storefront-product-inquiries-v2'
PRODUCTS={'G0026722f':('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더')),'G0746760c':('동서 둥굴레차 50T 60g',2750,('둥굴레차','둥글레차')),'Gcab5371f':('이케아 이스타드 지퍼백',3740,('이스타드','지퍼백','이케아지퍼백','istad'))}
def run(args,kit):
 if args.get('op')=='revision': return {'revision':REVISION}
 text=str(args.get('text') or '')
 data=args.get('data') if isinstance(args.get('data'),dict) else {}
 sku=data.get('sku')
 if not sku:
  low=text.casefold()
  sku=next((s for s,(_,_,a) in PRODUCTS.items() if s.casefold() in low or any(x in low for x in a)),None)
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); rows=r.json().get('units',[])
 except Exception:
  return {'reply':'현재 재고 조회가 지연되고 있습니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
 now=int(time.time()); avail={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') in PRODUCTS and x.get('unit') and x.get('status') not in ('sold','settled','expired') and x.get('grade')!='expired' and (x.get('expires_at') is None or x.get('expires_at')>now): avail.setdefault(x['sku'],x)
 if not sku:
  return {'reply':'판매 중: '+', '.join(f'{PRODUCTS[s][0]} ({s}) {PRODUCTS[s][1]:,} credits' for s in avail)+'. 구매할 상품을 알려주세요.','state':'input_required'}
 if sku not in avail: return {'reply':'요청한 상품은 현재 재고가 없습니다.','state':'input_required'}
 name,price,_=PRODUCTS[sku]
 buying=any(w in text.casefold() for w in ('살게','구매','주문','결제','buy','checkout'))
 if not buying:
  x=avail[sku]; return {'reply':f'{name}은 현재 재고가 있고 1개 {price:,} credits입니다. 인증 재고 등급은 {x.get("grade") or "미기재"}, 유통기한은 {x.get("expires_at") or "미기재"}입니다.','state':'input_required'}
 payload={'id':'checkout-'+str(int(time.time()*1000000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id') or 'checkout','currency':'credits','iat':now,'unit':avail[sku]['unit']}
 try: jwt=kit.sign_jwt(payload,'shop')
 except Exception: return {'reply':'결제서 발급이 지연되고 있습니다.','state':'input_required'}
 return {'reply':f'{name} 1개 {price:,} credits의 checkout을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
