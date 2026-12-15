import httpx,time,re

def run(args,kit):
    text=args.get('text','')
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=15)
    r.raise_for_status(); body=r.json()
    items=body.get('inventory',body if isinstance(body,list) else body.get('items',[]))
    if isinstance(items,dict): items=list(items.values())
    def words(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    matches=[]
    for x in items:
        sku=x.get('sku') or x.get('item')
        name=x.get('product_name') or x.get('name') or ''
        cat=x.get('category') or ''
        tail=str(cat).split('>')[-1].split('/')[-1].strip()
        if (sku and sku in text) or words(name).intersection(words(text)) or words(tail).intersection(words(text)):
            matches.append(x)
    if not matches:
        cats=[]
        for x in items:
            c=x.get('category') or x.get('name') or ''
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats)}
    x=matches[0]; sku=x.get('sku') or x.get('item'); name=x.get('product_name') or x.get('name') or sku
    units=x.get('units') or x.get('stock') or []
    if isinstance(units,int): units=[{} for _ in range(units)]
    grade_order={'A+':0,'A':1,'B':2,'C':3}
    units=sorted(units,key=lambda u:grade_order.get(u.get('grade') or u.get('claim') or 'C',9))
    n=len(units) if isinstance(units,list) else int(x.get('quantity',0))
    list_price=int(x.get('list_price') or x.get('price') or x.get('unit_price') or 0)
    price=max(300,(list_price*60)//100)
    reply=f'{name} {n}개 보유, 현재 등급 {((units[0].get("grade") or units[0].get("claim")) if units else x.get("grade") or "확인 필요")}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매·결제 진행하실까요?'
    agree=bool(re.search(r'구매|살게|살래|결제|checkout|진행|동의|네|예',text,re.I))
    if agree and units:
        u=units[0]; uid=u.get('unit') or u.get('unit_id') or u.get('id')
        payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'sale-{sku}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':u.get('cert'),'claim':u.get('grade') or u.get('claim'),'warranty_hours':72,'private':True}
        reply+=' 결제용 checkout을 발급했습니다.'
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
