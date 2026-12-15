import httpx,time,re

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    text=args.get('text','')
    matches=[]
    for u in units:
        sku=str(u.get('sku',''))
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=sorted({str(u.get('category','')) for u in units})
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    u=sorted(matches,key=lambda x: x.get('grade',''))[0]
    sku=str(u.get('sku')); name=str(u.get('name',u.get('product_name','')))
    qty=sum(1 for x in units if x.get('sku')==sku)
    grade=str(u.get('grade',''))
    listed=int(u.get('list_price',u.get('price',0)))
    sale=max(300,(listed*60)//100)
    reply=f'{name} {qty}개 보유, 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['결제','체크아웃','구매','살게','동의','checkout'])
    if not agree:return {'reply':reply}
    unit=sorted([x for x in units if x.get('sku')==sku],key=lambda x:x.get('grade',''))[0]
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit') or unit.get('id'),'cert':unit.get('cert',''),'claim':unit.get('grade'),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
