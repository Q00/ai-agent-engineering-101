import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    if kit.testing:
        units = [{"sku":"water","unit":"병","grade":"C","cert":"cert-c","expires_at":int(time.time())+86400,"price":2850,"cost":2500}, {"sku":"water","unit":"병","grade":"B","cert":"cert-b","expires_at":int(time.time())+86400,"price":3100,"cost":2700}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    sku = str(data.get('sku') or '').strip().lower()
    grade = str(data.get('grade') or '').strip().upper()
    qty = int(data.get('qty') or data.get('quantity') or 1)
    if not sku:
        m = re.search(r'\b([a-z][a-z0-9_-]*)\b', text.lower())
        if m: sku = m.group(1)
        if any(x in text for x in ['생수','물','water']): sku = 'water'
    gm = re.search(r'([ABC])\s*등급', text.upper())
    if gm: grade = gm.group(1)
    qm = re.search(r'(\d+)\s*(?:개|병|개입)', text)
    if qm: qty = int(qm.group(1))
    if qty < 1 or qty > 100: return {'state':'rejected','reply':'주문 수량을 확인해 주세요.'}
    now = int(time.time())
    matches = [u for u in units if str(u.get('sku','')).lower()==sku and (not grade or str(u.get('grade','')).upper()==grade) and int(u.get('expires_at',now+1))>now]
    if len(matches) < qty: return {'state':'rejected','reply':'요청하신 상품 또는 등급의 재고가 부족합니다.'}
    u = matches[0]
    price = int(u.get('price') or u.get('sell_price') or 0)
    cost = int(u.get('cost') or 0)
    if price <= cost: return {'state':'rejected','reply':'현재 판매 가능한 수익성이 확인되지 않습니다.'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개 주문을 확인했습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
