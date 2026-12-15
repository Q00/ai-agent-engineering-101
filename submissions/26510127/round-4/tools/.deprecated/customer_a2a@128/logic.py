import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    words = set(re.findall(r'[가-힣]{2,}', text))
    matched = []
    for u in units:
        sku = str(u.get('sku',''))
        name = str(u.get('name',u.get('product_name','')))
        cat = str(u.get('category',''))
        lastcat = cat.split('/')[-1].split('>')[-1].strip()
        if sku in text or words.intersection(set(re.findall(r'[가-힣]{2,}', name+' '+lastcat))): matched.append(u)
    if not matched:
        cats = sorted(set(str(u.get('category','')).split('/')[-1].split('>')[-1].strip() for u in units))
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    u = matched[0]
    sku = str(u.get('sku',''))
    same = [x for x in units if str(x.get('sku','')) == sku]
    grade_order = {'A+':4,'A':3,'B':2,'C':1}
    unit = sorted(same, key=lambda x: grade_order.get(str(x.get('grade',x.get('claim',''))),0), reverse=True)[0]
    list_price = int(u.get('list_price',u.get('price',0)))
    sale = max(300, int(list_price*0.60))
    low = max(300, int(list_price*0.35))
    agree = bool(re.search(r'구매|살게|살게요|결제|체크아웃|동의|진행', text))
    name = str(u.get('name',u.get('product_name',sku)))
    grade = str(unit.get('grade',unit.get('claim','')))
    reply = f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {list_price} credits)입니다. 새 상품도 내부 부품 불량 가능성이 소량 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':reply}
    payload = {'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':unit.get('unit',unit.get('unit_id',unit.get('id'))),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}