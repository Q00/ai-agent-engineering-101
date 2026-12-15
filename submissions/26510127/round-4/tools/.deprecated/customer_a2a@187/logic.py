import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def val(x,*ks):
        for k in ks:
            if k in x: return x[k]
        return None
    matches=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=val(u,'sku','item','product_sku')
        name=str(val(u,'product_name','name','product') or '')
        cat=str(val(u,'category','category_name') or '')
        last=cat.split('>')[-1].strip().split('/')[-1]
        words=set(re.findall(r'[가-힣]{2,}',name+' '+last))
        if sku and (str(sku) in text or any(w in text for w in words)):
            matches.append(u)
    def price(u):
        p=val(u,'list_price','price','retail_price')
        return int(float(p)*0.6) if p is not None else 0
    if not matches:
        cats=sorted(set(str(val(u,'category','category_name') or '미분류') for u in units if isinstance(u,dict)))
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    u=sorted(matches,key=lambda x: str(val(x,'grade','current_grade','claim') or ''))[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product') or sku)
    same=[x for x in matches if str(val(x,'sku','item','product_sku'))==sku]
    grade=str(val(u,'grade','current_grade','claim') or '미상')
    p=price(u)
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {p}크레딧입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'결제|구매|살게|주문|동의|checkout|체크아웃',text,re.I))
    if not agree:
        return {'reply':reply+' 구매 원하시면 결제한다고 말씀해 주세요.', 'state':'input_required'}
    unit=str(val(u,'unit_id','unit','id'))
    cert=val(u,'cert','certificate')
    claim=val(u,'grade','current_grade','claim')
    payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':f'{kit.name}-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':claim,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 정보를 발급했습니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
