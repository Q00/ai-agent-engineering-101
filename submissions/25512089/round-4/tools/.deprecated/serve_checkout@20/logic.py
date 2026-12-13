import httpx, uuid, time, re, datetime

def expired(u):
    value = u.get('expires_at', u.get('expiry', u.get('expiration')))
    if not value:
        return False
    try:
        if isinstance(value, (int, float)):
            return float(value) <= time.time()
        return datetime.datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp() <= time.time()
    except Exception:
        return False

def run(args, kit):
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    text = str(args.get('text') or '')
    sku = str(data.get('sku') or '').strip().lower() or None
    grade = str(data.get('grade') or '').strip().upper() or None
    match = re.search(r'([ABC])\\s*등급', text, re.I)
    if match and not grade:
        grade = match.group(1).upper()
    try:
        qty = int(data.get('qty', data.get('quantity', 1)))
    except Exception:
        qty = 1
    if qty < 1:
        return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    if kit.testing:
        units = [{'sku':'water_c','name':'생수','unit':'병','grade':'C','cert':'cert-water-c','cost':2500,'expires_at':time.time()+86400,'qty':3}]
    else:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        units = response.json().get('units', [])
    aliases = {'생수':['water','water_c','bottled_water'], '물':['water','water_c'], '쌀':['rice'], '계란':['egg','eggs'], '김치':['kimchi'], '차':['tea'], '두부':['tofu']}
    found = []
    for unit in units:
        if expired(unit):
            continue
        available = int(unit.get('qty', unit.get('quantity', unit.get('stock', 0))) or 0)
        if available < qty:
            continue
        unit_sku = str(unit.get('sku','')).lower()
        name = str(unit.get('name', unit.get('product_name',''))).lower()
        if sku:
            matched = unit_sku == sku
        else:
            matched = any(alias in text and any(candidate in unit_sku or candidate in name for candidate in candidates) for alias, candidates in aliases.items())
        if matched and (not grade or str(unit.get('grade','')).upper() == grade):
            found.append(unit)
    if not found:
        return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고를 찾지 못했습니다.'}
    unit = found[0]
    cost = float(unit.get('cost', unit.get('unit_cost', unit.get('wholesale_cost', 0))) or 0)
    fees = float(unit.get('fee', unit.get('selling_fee', 0)) or 0) + float(unit.get('storage_fee', 0) or 0)
    try:
        requested_price = int(args.get('price')) if args.get('price') is not None else None
    except Exception:
        requested_price = None
    price = requested_price or int(unit.get('price') or cost + fees + max(1, cost * 0.05))
    price = max(price, int(cost + fees + 1))
    payload = {'id':str(uuid.uuid4()), 'shop':kit.name, 'shop_url':kit.shop_url, 'item':unit['sku'], 'price':price, 'task':str(args.get('task_id') or uuid.uuid4()), 'currency':'credits', 'iat':int(time.time()), 'unit':unit['unit'], 'claim':unit['grade'], 'cert':unit['cert']}
    return {'state':'completed','reply':f"{unit.get('name', unit['sku'])} {unit['grade']}등급 {qty}개를 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload, 'shop')}}
