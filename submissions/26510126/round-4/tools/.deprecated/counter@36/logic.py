import re
import time
import uuid

import httpx

SKU = r'G[0-9A-F]{8}'
PURCHASE = re.compile(rf'({SKU})\s+([ABC])(?:\s*(?:등급|급))?\s+([1-9][0-9]*|[1-9][0-9]{{0,2}}(?:,[0-9]{{3}})+)\s*원\s+구매', re.IGNORECASE)

def defer(reason):
    return {'defer': True, 'why': reason}

def run(args, kit):
    data = args.get('data')
    if not isinstance(data, dict):
        data = {}
    text = str(args.get('text') or '').strip()
    match = PURCHASE.fullmatch(text)
    if match:
        sku, grade, amount = match.groups()
        price = int(amount.replace(',', ''))
        if data.get('checkout') is True and (str(data.get('sku', sku)).upper() != sku.upper() or str(data.get('grade', grade)).upper() != grade.upper() or data.get('price', price) != price):
            return defer('본문과 구매 데이터의 조건이 다릅니다.')
    elif not text and data.get('checkout') is True:
        sku, grade, price = data.get('sku'), data.get('grade'), data.get('price')
    else:
        return defer('정해진 구매 형식과 달라 직접 확인합니다.')
    sku = str(sku).upper()
    grade = str(grade).upper()
    if not re.fullmatch(SKU, sku) or grade not in ('A', 'B', 'C') or type(price) is not int or price <= 0:
        return defer('SKU·등급·가격을 확인해 주세요.')
    qty = data.get('qty', 1)
    if type(qty) is not int or qty != 1:
        return defer('수량은 한 개만 처리할 수 있습니다.')
    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        units = response.json()['units']
    except Exception:
        return defer('시장 재고를 조회하지 못했습니다.')
    now = int(time.time())
    for unit in units:
        if str(unit.get('sku', '')).upper() != sku or unit.get('grade') != grade or unit.get('list_price') != price:
            continue
        if unit.get('expires_at') and unit['expires_at'] <= now + 3700:
            continue
        payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': price, 'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()), 'currency': 'credits', 'iat': now, 'unit': unit['unit'], 'cert': unit['cert'], 'claim': grade, 'warranty_hours': 0}
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception:
            continue
        return {'reply': f'{unit["sku"]} {grade}등급 1개, {price:,}원입니다. 등급은 시장 재고 기록 기준이에요.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return defer('요청 조건으로 결제서를 발급할 수 있는 재고를 확인하지 못했습니다.')
