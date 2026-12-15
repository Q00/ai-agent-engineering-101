import json, time, httpx

def run(args, kit):
    text=args.get('text','')
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20).json()
    units=inv.get('units',inv.get('result',[]))
    asked=[]
    low=text.lower()
    for u in units:
        if u.get('sku','').lower() in low or u.get('name','').lower() in text:
            asked.append(u)
    if not asked:
        with open('missed.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps({'sku':None,'name':text,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
        return {'reply':'요청하신 상품은 현재 재고가 없습니다. 원하시는 SKU나 상품명을 다시 알려주세요.','state':'completed'}
    u=asked[0]
    qty=sum(1 for x in units if x.get('sku')==u.get('sku'))
    agreed=any(w in text for w in ['구매','살게','주문','결제','구입','동의'])
    if agreed:
        card=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=20).json()
        maxh=card.get('maximum_warranty_hours',card.get('warranty_hours',0))
        payload={'sku':u['sku'],'qty':1,'claim':u.get('grade'),'warranty_hours':maxh,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f"{u['name']} {u['sku']} {u.get('grade')}등급 1개, {u.get('list_price')}크레딧으로 결제 안내를 보냈습니다.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'claim':u.get('grade'),'warranty_hours':maxh,'private':True},'state':'completed'}
    return {'reply':f"{u['name']}({u['sku']}) {qty}개 재고, 현재 {u.get('grade')}등급, 개당 {u.get('list_price')}크레딧입니다. 구매하시려면 구매 의사를 알려주세요.",'state':'completed'}
