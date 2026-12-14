import httpx,time,uuid

def run(args,kit):
    text=(args.get('text') or '').strip(); data=args.get('data') or {}
    try:
        r=httpx.get(kit.market+'/api/shop/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        if r.status_code!=200: return {'defer':True}
        body=r.json(); units=body.get('units',[])
    except Exception: return {'defer':True}
    units=[u for u in units if u.get('sku')=='G006cebbb']
    prices={'A':29000,'B':27000,'C':24000}
    if not units: return {'reply':'현재 양털 토퍼 S 재고가 없습니다.','state':'completed'}
    grade=next((g for g in prices if g+'급' in text or data.get('grade')==g),None)
    if grade and any(k in text for k in ['구매','주문','살게','결제']):
        candidates=[u for u in units if u.get('grade')==grade and prices[grade]-prices[grade]//100-210>u['cost']]
        if not candidates: return {'reply':'요청하신 등급은 현재 판매 가능한 재고가 없습니다.','state':'completed'}
        u=candidates[0]; uid=uuid.uuid4().hex
        payload={'id':uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':prices[grade],'task':uid,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':grade,'warranty_hours':0}
        return {'reply':f'{grade}급 1개 {prices[grade]:,}크레딧입니다. 보증은 별도 제공하지 않습니다. 결제용 체크아웃을 보내드립니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    parts=[f"{g}급 {sum(u.get('grade')==g for u in units)}개({p:,}크레딧)" for g,p in prices.items() if any(u.get('grade')==g for u in units)]
    return {'reply':'양털 토퍼 S 재고는 '+', '.join(parts)+'입니다. 원하시는 등급과 수량을 말씀해 주세요. 보증은 별도 제공하지 않습니다.','state':'input_required'}
