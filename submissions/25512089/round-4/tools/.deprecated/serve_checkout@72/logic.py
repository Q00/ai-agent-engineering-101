import httpx, re, time, uuid

def parse_request(args):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    sku = data.get('sku') or data.get('item')
    grade = data.get('grade') or data.get('claim')
    qty = data.get('qty') or data.get('quantity') or 1
    aliases = {'생수':'water','물':'water','쌀':'rice','계란':'eggs','달걀':'eggs','김치':'kimchi','차':'tea','두부':'tofu','채소':'vegetables'}
    if not sku:
        for name, value in aliases.items():
            if name in text:
                sku = value
                break
    if not grade:
        match = re.search(r'([ABCabc])\s*등급', text)
        if match:
            grade = match.group(1).upper()
    match = re.search(r'(?:수량|qty|quantity)?\s*(\d+)\s*(?:개|병|봉|팩|kg|단위)?', text, re.I)
    if match:
        qty = int(match.group(1))
    try:
        qty = int(qty)
    except Exception:
        qty = 0
    return str(sku).strip() if sku else '', str(grade).upper() if grade else None, qty

def run(args, kit):
    sku, grade, qty = parse_request(args)
    if not sku or qty < 1:
        return {'state':'rejected','reply':'상품명과 수량을 확인해 주세요.'}
    if kit.testing:
        units = [
            {'sku':'water','unit':'water-unit-1','grade':'C','cert':'cert-water-1','price':2850,'cost':2400,'expires_at':int(time.time())+86400},
            {'sku':'rice','unit':'rice-unit-1','grade':'B','cert':'cert-rice-1','price':3100,'cost':2600,'expires_at':int(time.time())+86400}
        ]
    else:
        response = httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        response.raise_for_status()
        units = response.json()['units']
    now = int(time.time())
    matches = []
    for unit in units:
        unit_sku = str(unit.get('sku',''))
        name = str(unit.get('name',''))
        if sku.lower() not in unit_sku.lower() and sku.lower() not in name.lower() and unit_sku.lower() not in sku.lower():
            continue
        if grade and str(unit.get('grade','')).upper() != grade:
            continue
        expiry = unit.get('expires_at') or unit.get('expiry') or unit.get('expires')
        if expiry:
            try:
                if isinstance(expiry, str): expiry = int(expiry)
                if int(expiry) <= now: continue
            except Exception:
                continue
        price = int(unit.get('price') or unit.get('sell_price') or unit.get('catalog_price') or 0)
        cost = int(unit.get('cost') or unit.get('unit_cost') or 0)
        if price <= 0 or price < cost: continue
        matches.append(unit)
    if len(matches) < qty:
        return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    unit = matches[0]
    price = int(unit.get('price') or unit.get('sell_price') or unit.get('catalog_price'))
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':unit['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit['unit'],'claim':unit['grade'],'cert':unit['cert']}
    return {'state':'completed','reply':f"{unit['sku']} {unit['grade']}등급 {qty}개를 개당 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}

def _run(args, kit):
    return run(args, kit)