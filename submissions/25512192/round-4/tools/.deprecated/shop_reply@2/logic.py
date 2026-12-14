import httpx,time,uuid

def run(args,kit):
    text=(args.get('text') or '').strip()
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json().get('data',r.json()).get('units',[])
    except Exception:
        return {'reply':'안녕하세요. 지금 재고 확인이 어려워요. 잠시 뒤 다시 문의해 주시겠어요?','state':'input_required'}
    units=[u for u in units if u.get('kind')!='food' or (u.get('expires_at') or 0)>time.time()]
    if not units:
        return {'reply':'안녕하세요. 지금 판매 가능한 재고가 없습니다. 찾으시는 물건을 말씀해 주시면 참고하겠습니다.','state':'input_required'}
    data=args.get('data') or {}
    sku=data.get('sku') or data.get('item') if isinstance(data,dict) else None
    matching=[u for u in units if u['sku']==sku or u['sku'].lower() in text.lower() or any(k in text for k in ['키친타올','행주','홀더','거치대','주방']) and u['sku']=='G0026722f']
    if not matching:
        names='; '.join(dict.fromkeys(u['name']+' ('+u['sku']+')' for u in units))
        return {'reply':'안녕하세요. 현재 재고는 '+names+'입니다. 찾으시는 상품명이나 SKU를 알려주세요.','state':'input_required'}
    u=matching[0]; price=max(int(u.get('list_price',4500)),int((u['cost']+210)/0.99)+1)
    if any(w in text.lower() for w in ['구매','주문','결제','살게','사겠습니다','checkout','buy']) or (isinstance(data,dict) and data.get('checkout')):
        task=str(uuid.uuid4()); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade']}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f"네, {u['name']} {u['grade']}급 한 개는 {price:,}크레딧입니다. 서명된 체크아웃으로 주문과 결제를 진행해 주세요. 재고는 결제 확정 전까지 보장되지 않습니다.",'data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':f"안녕하세요. {u['name']} 재고가 있습니다. 현재 안내 상품은 {u['grade']}급이고 한 개 {price:,}크레딧입니다. 구매를 원하시면 말씀해 주세요.",'state':'input_required'}
