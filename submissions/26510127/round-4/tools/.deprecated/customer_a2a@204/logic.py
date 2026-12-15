import httpx, re, time, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    raw=r.json()
    units=raw.get('inventory',raw if isinstance(raw,list) else [])
    words=set(re.findall(r'[가-힣]{2,}',text))
    matched=[]; categories=[]
    for u in units:
        sku=str(u.get('sku','')); name=str(u.get('product_name',u.get('name',''))); cat=str(u.get('category',''))
        categories.append(cat)
        tail=re.split(r'[>/]',cat)[-1].strip()
        terms=set(re.findall(r'[가-힣]{2,}',name+' '+tail))
        if sku in text or words & terms: matched.append(u)
    if not matched:
        cats='·'.join(dict.fromkeys(c for c in categories if c)) or '현재 등록된 상품 없음'
        return {'reply':'현재 보유 카테고리: '+cats,'state':'completed'}
    grouped={}
    for u in matched: grouped.setdefault(str(u.get('sku')),[]).append(u)
    rank={'A+':0,'A':1,'B':2,'C':3}
    lines=[]
    for sku,arr in grouped.items():
        arr.sort(key=lambda x:rank.get(str(x.get('grade','')),99))
        u=arr[0]; lp=int(u.get('list_price',u.get('price',0))); sale=max(300,int(lp*.60))
        lines.append(f"{u.get('product_name',u.get('name',sku))} {len(arr)}개, 현재 등급 {u.get('grade','미상')}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)")
    reply='; '.join(lines)+'입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|주문',text,re.I))
    if not agree: return {'reply':reply,'state':'input_required'}
    sku,arr=next(iter(grouped.items())); arr.sort(key=lambda x:rank.get(str(x.get('grade','')),99)); u=arr[0]
    lp=int(u.get('list_price',u.get('price',0))); price=max(300,int(lp*.60))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('id')),'cert':u.get('cert',''),'claim':u.get('grade'),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 서명을 첨부합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}