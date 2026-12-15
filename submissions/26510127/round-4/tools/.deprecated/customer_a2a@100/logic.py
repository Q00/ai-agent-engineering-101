import time, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=h, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    matched = []
    cats = set()
    for u in units:
        sku = str(u.get('sku',''))
        name = str(u.get('product_name',u.get('name','')))
        cat = str(u.get('category',''))
        cats.add(cat)
        words = set([sku])
        words.update(x for x in (name+' '+cat).split() if len(x)>=2)
        tail = cat.split('/')[-1].strip()
        if len(tail)>=2: words.add(tail)
        if any(w and w in text for w in words): matched.append(u)
    if not matched:
        return {'reply':'현재 보유 카테고리: '+', '.join(sorted(cats)), 'state':'completed'}
    sku = str(matched[0].get('sku'))
    same = [u for u in units if str(u.get('sku'))==sku]
    grades = {'A+':4,'A':3,'B':2,'C':1}
    unit = sorted(same, key=lambda u: grades.get(str(u.get('grade',u.get('claim',''))),0), reverse=True)[0]
    name = str(unit.get('product_name',unit.get('name',sku)))
    grade = str(unit.get('grade',unit.get('claim','')))
    list_price = int(unit.get('list_price',unit.get('price',0)))
    sale = max(300, int(list_price*0.60))
    reply = f'{name} {len(same)}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree = any(x in text.lower() for x in ['구매','살게','결제','checkout','체크아웃','주문'])
    if not agree: return {'reply':reply,'state':'completed'}
    p = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'claim':grade,'warranty_hours':72,'private':True}
    if unit.get('cert') is not None: p['cert']=unit['cert']
    return {'reply':reply+' 결제용 checkout을 보내드립니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}