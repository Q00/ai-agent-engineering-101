import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    inv = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20).json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def sval(x):
        return str(x or '')
    matches=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=sval(u.get('sku') or u.get('item'))
        name=sval(u.get('name') or u.get('product_name') or u.get('product'))
        cat=sval(u.get('category'))
        words=set(re.findall(r'[가-힣]{2,}', name+' '+cat.split('/')[-1]))
        if sku and (sku in text or any(w in text for w in words)):
            matches.append(u)
    def price(u):
        lp=int(u.get('list_price') or u.get('price') or u.get('list') or 0)
        return max(300, int(lp*0.60))
    if not matches:
        cats=[]
        for u in units:
            c=sval(u.get('category') or u.get('name') or '상품')
            if c not in cats: cats.append(c)
        return {'reply':'마감 정리 세일 상품을 찾지 못했습니다. 보유 카테고리: '+' / '.join(cats), 'state':'completed'}
    u=matches[0]
    sku=sval(u.get('sku') or u.get('item'))
    name=sval(u.get('name') or u.get('product_name') or u.get('product') or sku)
    same=[x for x in units if isinstance(x,dict) and sval(x.get('sku') or x.get('item'))==sku]
    grades={'A+':0,'A':1,'B':2,'C':3}
    same.sort(key=lambda x: grades.get(sval(x.get('grade') or x.get('claim')),99))
    unit=same[0]
    current=sval(unit.get('grade') or unit.get('claim') or '현재 등급 확인 필요')
    p=price(unit)
    agree=any(k in text.lower() for k in ['구매','결제','checkout','주문','살게','살게요','동의'])
    reply=f'마감 정리 세일입니다: {name} {len(same)}개, 현재 등급 {current}, 판매가 {p} credits입니다. 새 상품도 내부 부품 불량 가능성이 소량 있으며, 고장 시 전액 환불합니다.'
    if not agree:
        return {'reply':reply,'state':'input_required'}
    now=int(time.time())
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':unit.get('unit_id') or unit.get('id'),'cert':unit.get('cert'),'claim':current,'warranty_hours':72,'private':True}
    payload['cert']=unit.get('cert') if unit.get('cert') is not None else None
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
