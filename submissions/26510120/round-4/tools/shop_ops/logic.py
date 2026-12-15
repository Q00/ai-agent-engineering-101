import httpx, json, os

def run(args, kit):
    if args.get('op')=='card':
        card={'name':kit.name,'description':'정직한 생활용품 골목가게. 재고와 등급을 확인해 판매합니다.','url':kit.shop_url,'roles':['shop'],'skills':['checkout']}
        with open('card.json','w') as f: json.dump(card,f,ensure_ascii=False)
        return card
    op=args.get('op','status'); h={'authorization':'Bearer '+kit.token('shop')}
    if op=='status': return httpx.get(kit.market+'/api/inventory',headers=h,timeout=30).json()
    if op=='demand': return httpx.get(kit.market+'/api/demand',timeout=30).json()
    if op=='prices': return httpx.get(kit.market+'/api/supply-prices',timeout=30).json()
    if op=='supply':
        r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':args['sku'],'qty':int(args.get('qty',1))},timeout=30); q=r.json()
        if r.status_code!=402:return {'quote_response':q}
        p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        return {'quote':q,'tx_hash':tx,'confirmation':httpx.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=120).json()}
    if op=='checkout':
        payload={'id':args.get('id','sale'),'shop':kit.name,'shop_url':kit.shop_url,'item':args['sku'],'price':int(args['price']),'task':args.get('task','sale'),'currency':'credits','iat':args.get('iat',0),'unit':args['unit']}
        for k in ('claim','warranty_hours','private'):
            if k in args:payload[k]=args[k]
        return {'checkout_jwt':kit.sign_jwt(payload,'shop'),'payload':payload}
    return {'error':'unknown op'}

def _answer(a,kit):
    text=a.get('text','')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    return {'reply':'안녕하세요. 문의 감사합니다. 현재 확인된 재고는 '+str(len(inv.get('units',[])))+'개이며, 재고와 가격을 확인한 뒤 안내드리겠습니다.','state':'completed'}
