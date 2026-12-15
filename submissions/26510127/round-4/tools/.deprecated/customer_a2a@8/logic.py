import json,time,httpx,re

def run(args,kit):
    text=args.get('text','')
    headers={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20).json()
    units=inv.get('units',inv.get('result',[]))
    low=text.lower()
    hit=next((u for u in units if (u.get('sku') or '').lower() in low or (u.get('name') and u['name'].lower() in low)),None)
    if hit:
        sku=hit.get('sku'); same=[u for u in units if u.get('sku')==sku]
        qty=len(same); grade=hit.get('grade','미상'); price=hit.get('price') or hit.get('list_price')
        agreed=any(w in text for w in ['구매','살게','주문','결제','구입','사겠습니다'])
        if agreed:
            card=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=20).json()
            maximum=card.get('maximum_warranty_hours',card.get('warranty_hours',0))
            payload={'sku':sku,'qty':1,'claim':grade,'warranty_hours':maximum,'private':True}
            return {'reply':f'{sku} 한 개 주문을 접수합니다. 현재 등급은 {grade}등급입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'claim':grade,'warranty_hours':maximum,'private':True},'state':'completed'}
        return {'reply':f'{hit.get("name")} ({sku}) {qty}개, 현재 {grade}등급, {price}크레딧입니다. 구매를 원하시면 “구매”라고 말씀해 주세요.','state':'completed'}
    cat=httpx.get(kit.market+'/api/wholesale/catalog',timeout=20).json()
    items=cat.get('result',cat if isinstance(cat,list) else [])
    words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',low) if len(w)>1]
    candidates=[]
    for item in items:
        sku=item.get('sku')
        stock=[u for u in units if u.get('sku')==sku]
        hay=(item.get('name','')+' '+item.get('category','')).lower()
        if stock and any(w in hay for w in words):
            candidates.append((item,stock))
    with open('missed.jsonl','a',encoding='utf-8') as f:
        f.write(json.dumps({'sku':None,'name':text,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
    suggestions=[]
    for item,stock in candidates[:2]:
        u=stock[0]; suggestions.append(f'{u.get("sku")} {u.get("name")} {len(stock)}개 {u.get("grade","미상")}등급 {u.get("price") or u.get("list_price")}크레딧')
    reply='요청 상품은 현재 재고가 없습니다.'
    if suggestions: reply+=' 대신 동종 카테고리 재고: '+'; '.join(suggestions)
    return {'reply':reply,'state':'completed'}
