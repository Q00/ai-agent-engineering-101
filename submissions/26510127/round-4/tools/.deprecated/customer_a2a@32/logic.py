import httpx,time,re,uuid

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    items=inv.get('items',inv.get('inventory',inv if isinstance(inv,list) else []))
    text=args.get('text','')
    def val(x,*ks):
        for k in ks:
            if k in x:return x[k]
        return ''
    matches=[]
    for x in items:
        if val(x,'quantity','qty','count') in (0,'0',None): continue
        name=str(val(x,'product_name','name','product'))
        cat=str(val(x,'category','categories'))
        sku=str(val(x,'sku','item'))
        words=[sku]+re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1])
        if any(w and w in text for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in items:
            c=str(val(x,'category','categories'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats)}
    x=matches[0]
    sku=str(val(x,'sku','item')); name=str(val(x,'product_name','name','product'))
    qty=int(val(x,'quantity','qty','count') or 0); grade=str(val(x,'grade','current_grade','claim') or '미기재')
    listp=int(val(x,'list_price','price','msrp') or 0); sale=max(300,(listp*60)//100)
    unitlist=x.get('units',[]); unit=sorted(unitlist,key=lambda u:str(u.get('grade','')))[0] if unitlist else x
    agree=bool(re.search(r'(구매|살게|결제|checkout|주문|동의)',text,re.I))
    reply=f'{name} {qty}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':reply}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit') or unit.get('id'),'cert':unit.get('cert',''),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}