import time, re, uuid, httpx

def run(args, kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
    raw=r.json()
    items=raw.get('items',raw if isinstance(raw,list) else [])
    matches=[]
    for item in items:
        name=str(item.get('name',''))
        sku=str(item.get('sku',''))
        category=str(item.get('category','')).split('/')[-1]
        words=[sku]+re.findall(r'[가-힣]{2,}',name+' '+category)
        if any(w in text for w in words): matches.append(item)
    if not matches:
        cats=[]
        for item in items:
            c=str(item.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats),'state':'completed'}
    item=matches[0]
    units=item.get('units') or []
    if not isinstance(units,list): units=[]
    def grade(u): return str(u.get('grade',item.get('grade','')))
    rank={'S':0,'A':1,'B':2,'C':3}
    unit=sorted(units,key=lambda u:rank.get(grade(u),9))[0] if units else item
    qty=len(units) if units else int(item.get('quantity',item.get('stock',0)))
    list_price=int(item.get('list_price',item.get('price',0)))
    sale=max(300,(list_price*60)//100)
    reply=f"{item.get('name',item.get('sku',''))} {qty}개 보유, 현재 등급 {grade(unit)}, 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다."
    agree=any(k in text.lower() for k in ['checkout','구매','살게','결제','동의','주문'])
    if not agree: return {'reply':reply,'state':'input_required'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':str(item.get('sku')),'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('id',unit.get('unit_id')),'cert':unit.get('cert',''),'claim':grade(unit),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
