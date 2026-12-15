import time, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    groups = {}
    for u in units:
        sku = u.get('sku') or u.get('item')
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    def words(u):
        name = str(u.get('product_name') or u.get('name') or u.get('product') or '')
        cat = str(u.get('category') or '')
        tail = cat.split('/')[-1].split('>')[-1].strip()
        return name + ' ' + tail
    matched=[]
    for sku, us in groups.items():
        blob=' '.join(words(u) for u in us)
        if sku in text or any(w in text for w in set(re.findall(r'[가-힣]{2,}', blob))):
            matched.append((sku,us))
    if not matched:
        cats=[]
        for us in groups.values():
            if us: cats.append(str(us[0].get('category') or us[0].get('product_name') or '상품'))
        return {'reply':'현재 보유 카테고리: ' + ', '.join(dict.fromkeys(cats)), 'state':'completed'}
    sku, us = matched[0]
    def grade(u): return str(u.get('grade') or u.get('current_grade') or '미정')
    rank={'A':0,'새상품':0,'신품':0,'B':1,'C':2}
    us=sorted(us,key=lambda u:rank.get(grade(u),9))
    u=us[0]
    name=str(u.get('product_name') or u.get('name') or sku)
    list_price=int(u.get('list_price') or u.get('price') or u.get('msrp') or 0)
    sale=max(300, int(list_price*0.60))
    reply=(f'마감 정리 세일입니다! {name} {len(us)}개, 현재 등급 {grade(u)}, closing-sale 가격 {sale} credits입니다. '
           '새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불해드립니다.')
    agree=bool(re.search(r'구매|살게|결제|checkout|주문|사고 싶|구입', text, re.I))
    if not agree:
        return {'reply':reply,'state':'completed'}
    unit=str(u.get('unit') or u.get('unit_id') or u.get('id'))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert') if u.get('cert') is not None else None,'claim':grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
