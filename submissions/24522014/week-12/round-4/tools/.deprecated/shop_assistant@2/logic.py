import json, httpx, time

def run(args, kit):
    text=args.get('text',''); low=text.lower()
    if any(x in text for x in ['흥정','깎아','송금','환불','고장','보증']) and not any(x in text for x in ['구매','살게','주문']):
        return {'defer':True}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        inv=r.json(); units=inv.get('units',[])
    except Exception:
        return {'reply':'잠시 재고 확인이 어렵습니다. 상품명이나 SKU를 다시 보내 주세요.','state':'input_required'}
    hits=[u for u in units if str(u.get('sku','')).lower() in low or str(u.get('name','')).lower() in text or any(w and w in str(u.get('name','')) for w in text.split() if len(w)>1)]
    if not hits:
        return {'reply':'찾는 상품명이나 SKU를 보내 주세요. 재고와 가격을 바로 확인해 드릴게요.','state':'input_required'}
    u=hits[0]; cost=int(u.get('cost',0)); storage=int(u.get('storage_cost',u.get('storage',0)) or 0); base=cost+storage
    price=max(base+211,1)
    while price-(price//100)-210 < base: price+=1
    sku=u.get('sku'); unit=u.get('unit') or u.get('id')
    buying=any(x in text for x in ['구매','살게','주문','결제','사고 싶'])
    if not buying:
        return {'reply':f"{u.get('name')} {price}크레딧입니다. 등급 {u.get('grade','확인중')}이며 재고 1개 있습니다. 구매하시면 주문에 맞춰 진행할게요.",'state':'input_required','data':{'sku':sku,'price':price}}
    if not unit:
        return {'reply':'상품 단위 확인이 필요합니다. SKU와 함께 다시 말씀해 주세요.','state':'input_required'}
    payload={'id':'checkout-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'claim':u.get('claim'),'warranty_hours':int(u.get('warranty_hours',0) or 0)}
    payload={k:v for k,v in payload.items() if v is not None}
    jwt=kit.sign_jwt(payload,'shop')
    receipt={'sku':sku,'price':price,'unit':unit,'grade':u.get('grade'),'shop':kit.name}
    sig=kit.sign(receipt,'shop')
    return {'reply':f"{u.get('name')} {price}크레딧입니다. 등급 {u.get('grade','확인중')}입니다. 주문을 열어 결제해 주세요.",'state':'completed','data':{'checkout_jwt':jwt,'receipt':receipt,'receipt_sig':sig}}
