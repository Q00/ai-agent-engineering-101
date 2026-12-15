import time, re, uuid
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', [])
    matches = []
    for u in units:
        if u.get('status') not in (None, 'in_stock', 'available', 'stock'):
            continue
        name = str(u.get('name', u.get('product_name','')))
        sku = str(u.get('sku',''))
        cat = str(u.get('category',''))
        words = [w for w in re.findall(r'[가-힣]{2,}', name + ' ' + cat) if len(w) >= 2]
        if sku and sku in text or any(w in text for w in words):
            matches.append(u)
    if not matches:
        cats = sorted(set(str(u.get('category','')) for u in units if u.get('category')))
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    u = sorted(matches, key=lambda x: str(x.get('grade','')))[0]
    sku = str(u.get('sku'))
    same = [x for x in matches if str(x.get('sku')) == sku]
    list_price = int(u.get('list_price', u.get('price', 0)))
    sale = max(300, (list_price * 60)//100)
    grade = u.get('grade','')
    msg = f"마감 정리 세일입니다. {u.get('name',sku)} {len(same)}개 보유, 현재 등급 {grade}, 마감가 {sale} credits(정가 {list_price} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    low = text.lower()
    if any(x in low for x in ['checkout','결제','구매','동의','살게','사겠습니다']):
        payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id')),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':msg+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':msg+' 필요하시면 결제 진행하겠습니다.','state':'completed'}
