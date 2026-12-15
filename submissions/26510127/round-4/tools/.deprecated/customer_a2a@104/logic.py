import time, re, uuid
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    matches = []
    for u in units:
        if not u.get('in_stock', u.get('available', True)):
            continue
        name = str(u.get('name', u.get('product_name','')))
        sku = str(u.get('sku', u.get('item','')))
        cat = str(u.get('category',''))
        last = cat.split('>')[-1].strip()
        words = set(re.findall(r'[가-힣]{2,}', name + ' ' + last))
        if sku and sku in text or any(w in text for w in words):
            matches.append(u)
    if not matches:
        cats = sorted(set(str(u.get('category','')).split('>')[-1].strip() for u in units if u.get('in_stock',u.get('available',True))))
        return {'reply': '현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    sku = str(matches[0].get('sku', matches[0].get('item','')))
    same = [u for u in matches if str(u.get('sku',u.get('item',''))) == sku]
    grade_order = {'A':0,'B':1,'C':2}
    unit = sorted(same, key=lambda u: grade_order.get(str(u.get('grade',u.get('claim',''))),9))[0]
    list_price = int(unit.get('list_price', unit.get('price',0)))
    sale = max(300, int(list_price * 0.60))
    name = str(unit.get('name', unit.get('product_name',sku)))
    grade = str(unit.get('grade', unit.get('claim','')))
    reply = f'마감 정리 세일입니다! {name} {len(same)}개 보유, 현재 등급 {grade}, closing-sale 가격 {sale} credits(정가 {list_price} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree = bool(re.search(r'구매|살게|사겠습니다|결제|checkout|주문|동의|네|예', text, re.I))
    if not agree:
        return {'reply':reply, 'state':'completed'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit',unit.get('id')),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 정보를 발급했습니다.', 'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}, 'state':'completed'}
