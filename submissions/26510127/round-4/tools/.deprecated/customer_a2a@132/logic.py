import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status()
    body=r.json(); units=body.get('inventory',body.get('items',body if isinstance(body,list) else []))
    if isinstance(units,dict): units=units.get('units',units.get('items',[]))
    words=set(re.findall(r'[가-힣]{2,}',text)); matched=[]; cats=[]
    for u in units:
        sku=str(u.get('sku',u.get('item',''))); name=str(u.get('name',u.get('product_name',u.get('product','')))); cat=str(u.get('category','')); cats.append(cat)
        last=cat.split('/')[-1].split('>')[-1].strip()
        if sku in text or any(w in name or w in last for w in words): matched.append(u)
    if not matched:
        vals=[]
        for c in cats:
            if c and c not in vals: vals.append(c)
        return {'reply':'마감 정리 세일 보유 카테고리: '+(', '.join(vals) if vals else '없음')+'.','state':'completed'}
    u0=matched[0]; sku=str(u0.get('sku',u0.get('item',''))); same=[u for u in units if str(u.get('sku',u.get('item','')))==sku]
    name=str(u0.get('name',u0.get('product_name',u0.get('product','')))); grade=str(u0.get('grade',u0.get('current_grade',''))); lp=int(u0.get('list_price',u0.get('price',u0.get('credits',0)))); sale=max(300,int(lp*.60))
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(구매|살게|사겠|결제|체크아웃|checkout|동의|진행)',text,re.I): return {'reply':reply,'state':'input_required'}
    unit=sorted(same,key=lambda x:str(x.get('grade',x.get('current_grade',''))))[0]
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit',unit.get('unit_id',unit.get('id'))),'cert':unit.get('cert',''),'claim':unit.get('grade',unit.get('current_grade','')),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
