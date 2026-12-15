import time,re,uuid,httpx

def run(args,kit):
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    inv=r.json()
    rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    text=str(args.get('text',''))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def units(row):
        u=val(row,'units','stock','inventory')
        if isinstance(u,list):return u
        n=val(row,'quantity','qty','count') or 0
        return [{'id':str(i+1),'grade':val(row,'grade','current_grade') or 'A','cert':val(row,'cert')} for i in range(int(n))]
    matches=[]
    for row in rows:
        sku=str(val(row,'sku','item','id') or '')
        name=str(val(row,'name','product_name','product') or '')
        cat=str(val(row,'category','category_name') or '').split('/')[-1]
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
        if sku and sku in text or any(w in text for w in words): matches.append((row,units(row),sku,name))
    if not matches:
        cats=[]
        for row in rows:
            c=str(val(row,'category','category_name') or '')
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    row,us,sku,name=matches[0]
    us=[u for u in us if isinstance(u,dict)]
    grade_order={'S':0,'A+':1,'A':2,'B+':3,'B':4,'C':5}
    us.sort(key=lambda u:grade_order.get(str(val(u,'grade','current_grade') or ''),99))
    listp=val(row,'list_price','listPrice','price','msrp') or val(us[0],'list_price','price')
    listp=int(listp)
    sale=max(300,(listp*60)//100)
    grade=str(val(us[0],'grade','current_grade') or val(row,'grade','current_grade') or '미상')
    qty=len(us)
    reply=f'마감 정리 세일입니다. {name} {qty}개 보유, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다(정가 {listp} credits).'
    agree=bool(re.search(r'구매|살게|결제|checkout|주문|동의|사겠습니다|살래',text,re.I))
    if not agree:return {'reply':reply,'state':'input_required'}
    u=us[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':str(val(u,'id','unit_id','unit') or ''),'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':str(val(u,'grade','current_grade') or grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
