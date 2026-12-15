import time, json, re, httpx

def run(args, kit):
    text=str(args.get('text',''))
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=15)
    r.raise_for_status()
    inv=r.json()
    rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    words=set(re.findall(r'[가-힣]{2,}',text))
    matches=[]
    for x in rows:
        if int(x.get('qty',x.get('quantity',0)) or 0)<=0: continue
        sku=str(x.get('sku',''))
        name=str(x.get('name',x.get('product_name','')))
        cat=str(x.get('category','')).split('/')[-1]
        if sku in text or any(w in name or w in cat for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            if int(x.get('qty',x.get('quantity',0)) or 0)>0:
                c=str(x.get('category','')).split('/')[-1]
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    x=matches[0]
    qty=int(x.get('qty',x.get('quantity',0)) or 0)
    sku=str(x.get('sku',''))
    name=str(x.get('name',x.get('product_name','')))
    grade=str(x.get('grade',x.get('current_grade','')))
    listed=int(x.get('list_price',x.get('price',0)) or 0)
    sale=max(300,(listed*60)//100)
    unit=(x.get('units') or x.get('stock') or [])[0]
    if isinstance(unit,str): unit={'unit':unit}
    agree=any(k in text.lower() for k in ['구매','살게','결제','checkout','주문','네'])
    reply=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':reply}
    uid=unit.get('unit_id',unit.get('id',unit.get('unit')))
    payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'task-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':unit.get('cert',''),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}