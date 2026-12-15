import time,re,httpx

def run(args,kit):
    text=str(args.get('text',''))
    h={'authorization':'Bearer '+kit.token('shop')}
    raw=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20).json()
    units=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    if isinstance(units,dict): units=units.get('items',units.get('units',[]))
    units=units if isinstance(units,list) else []
    matches=[]
    for u in units:
        sku=str(u.get('sku','')); name=str(u.get('name',u.get('product_name',''))); cat=str(u.get('category',''))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.rsplit('/',1)[-1]))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    def grade(u): return str(u.get('grade',u.get('current_grade','')))
    u=sorted(matches,key=grade,reverse=True)[0]
    sku=str(u.get('sku')); name=str(u.get('name',u.get('product_name',''))); g=grade(u)
    qty=u.get('qty',u.get('quantity',1)); lp=int(u.get('list_price',u.get('price',0))); price=max(300,lp*60//100)
    reply=f'마감 정리 세일입니다. {name} {qty}개, 현재 등급 {g}, 세일가 {price} credits(정가 {lp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'checkout|구매|결제|살게|동의|주문',text,re.I):
        unit=u.get('unit_id',u.get('unit'))
        p={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'claim':g,'warranty_hours':72,'private':True}
        if u.get('cert') is not None: p['cert']=u['cert']
        return {'reply':reply+' 결제용 체크아웃을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}