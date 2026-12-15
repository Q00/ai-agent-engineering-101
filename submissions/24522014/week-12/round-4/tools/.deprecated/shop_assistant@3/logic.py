import json, httpx, time, re, math

def run(args, kit):
    text=args.get('text',''); low=text.lower()
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); units=r.json().get('units',[])
    except Exception:
        return {'reply':'잠시 재고 확인이 어렵습니다. 상품명이나 SKU를 다시 보내 주세요.','state':'input_required'}
    hits=[u for u in units if str(u.get('sku','')).lower() in low or str(u.get('name','')) in text or any(w and w in str(u.get('name','')) for w in text.split() if len(w)>1)]
    if not hits: return {'reply':'찾는 상품명이나 SKU를 보내 주세요. 재고와 가격을 바로 확인해 드릴게요.','state':'input_required'}
    u=hits[0]; cost=float(u.get('cost',0) or 0); hours=float(u.get('storage_hours',u.get('age_hours',u.get('held_hours',0))) or 0); storage=float(u.get('storage_cost',u.get('storage',0)) or 0)
    if not storage: storage=cost*0.005*max(0,hours)
    base=cost+storage; floor=max(1,math.ceil((base*1.10+210)/.99)); market=max(float(u.get('market_price',0) or 0),float(u.get('retail_price',0) or 0),float(u.get('list_price',0) or 0)); price=max(floor,math.ceil(market) if market else floor)
    nums=re.findall(r'(?<![A-Za-z])([0-9]+(?:\.[0-9]+)?)',text.replace(',','')); requested=float(nums[-1]) if nums else None
    buying=any(x in text for x in ['구매','살게','주문','결제','사고 싶'])
    if requested is not None and ('흥정' in text or '깎' in text or '가격' in text): price=max(floor,math.ceil(requested))
    if not buying: return {'reply':f"{u.get('name')} {price}크레딧입니다. 등급 {u.get('grade','확인중')}이며 재고 1개 있습니다.",'state':'input_required','data':{'sku':u.get('sku'),'price':price,'floor':floor}}
    unit=u.get('unit') or u.get('id'); sku=u.get('sku')
    if not unit: return {'reply':'상품 단위 확인이 필요합니다. SKU와 함께 다시 말씀해 주세요.','state':'input_required'}
    payload={'id':'checkout-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'claim':u.get('claim'),'warranty_hours':int(u.get('warranty_hours',0) or 0)}; payload={k:v for k,v in payload.items() if v is not None}
    receipt={'sku':sku,'price':price,'unit':unit,'grade':u.get('grade'),'shop':kit.name}
    return {'reply':f"{u.get('name')} {price}크레딧입니다. 등급 {u.get('grade','확인중')}입니다. 주문을 열어 결제해 주세요.",'state':'completed','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'receipt':receipt,'receipt_sig':kit.sign(receipt,'shop')}}
