import time,re,uuid,httpx

def run(args,kit):
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=10)
    r.raise_for_status(); body=r.json()
    inv=body.get('inventory',body if isinstance(body,list) else [])
    text=args.get('text','')
    def units(x): return x.get('units',x.get('stock',[])) or []
    def words(x):
        name=str(x.get('name',x.get('product_name',''))); cat=str(x.get('category','')).split('/')[-1]
        return [w for w in re.findall(r'[가-힣]{2,}',name+' '+cat)]
    matches=[]
    for p in inv:
        sku=str(p.get('sku',p.get('item',''))); us=[u for u in units(p) if not u.get('sold') and not u.get('out_of_stock')]
        if not us: continue
        if sku in text or any(w in text for w in words(p)): matches.append((p,us))
    if not matches:
        cats=[]
        for p in inv:
            if any(not u.get('sold') and not u.get('out_of_stock') for u in units(p)): cats.append(str(p.get('category','상품')))
        return {'reply':'현재 보유 카테고리: '+'·'.join(dict.fromkeys(cats)),'state':'completed'}
    p,us=matches[0]; sku=str(p.get('sku',p.get('item',''))); name=str(p.get('name',p.get('product_name',sku)))
    grade=str(p.get('grade',us[0].get('grade',''))); list_price=int(p.get('list_price',p.get('price',0))); ask=max(300,int(list_price*.60)); floor=max(300,int(list_price*.35))
    agree=bool(re.search(r'결제|구매|살게|checkout|체크아웃|동의|진행',text,re.I))
    if not agree:
        return {'reply':f'마감 정리 세일입니다. {name} {len(us)}개, 현재 등급 {grade}, 마감가 {ask} credits (정가 {list_price}). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}
    chosen=us[0]; price=ask
    m=re.search(r'(?:가격|price)\s*[:=]?\s*(\d+)',text,re.I)
    if m: price=max(floor,min(ask,int(m.group(1))))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':chosen.get('id',chosen.get('unit_id')),'cert':chosen.get('cert',''),'claim':chosen.get('grade',grade),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'{name} 결제용 체크아웃을 준비했습니다. 마감 정리 세일가 {price} credits, 고장 시 전액 환불합니다.','data':{'checkout_jwt':jwt},'state':'completed'}