import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    rows = []
    for u in units:
        if not isinstance(u, dict): continue
        sku = u.get('sku') or u.get('item')
        name = u.get('name') or u.get('product_name') or u.get('product') or ''
        cat = u.get('category') or ''
        grade = u.get('grade') or u.get('claim') or 'unknown'
        unit = u.get('unit') or u.get('unit_id') or u.get('id')
        price = u.get('list_price', u.get('price', u.get('listPrice', 0)))
        cert = u.get('cert')
        if sku is not None: rows.append({'raw':u,'sku':str(sku),'name':str(name),'category':str(cat),'grade':str(grade),'unit':unit,'list':int(price or 0),'cert':cert})
    words = set(re.findall(r'[가-힣]{2,}', text))
    def hit(x):
        last = x['category'].split('/')[-1].split('>')[-1].strip()
        return x['sku'] in text or any(w in x['name'] or w in last for w in words)
    matches = [x for x in rows if hit(x)]
    if not matches:
        cats = []
        for x in rows:
            c = x['category'] or '기타'
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    x = sorted(matches, key=lambda z: (z['grade'].lower() in ('a','new','최상','새상품'), z['grade']), reverse=True)[0]
    sale = max(300, int(x['list'] * 0.60))
    low = max(300, int(x['list'] * 0.35))
    agree = bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|동의|진행)', text, re.I))
    count = sum(1 for z in rows if z['sku'] == x['sku'])
    reply = f"마감 정리 세일입니다. {x['name']}({x['sku']}) {count}개 보유, 현재 등급 {x['grade']}, 정가 {x['list']} credits, 마감가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액 환불합니다."
    if agree:
        payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':sale,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':x['unit'],'cert':x['cert'],'claim':x['grade'],'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제를 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply+' 협의 가능한 최저 마감가는 '+str(low)+' credits입니다.','state':'input_required'}
