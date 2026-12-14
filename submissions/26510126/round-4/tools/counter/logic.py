import datetime
import re
import time
import uuid

import httpx

SKU = r'G[0-9A-F]{8}'
PURCHASE = re.compile(rf'({SKU})\s+([ABC])(?:\s*(?:등급|급))?\s+([1-9][0-9]*|[1-9][0-9]{{0,2}}(?:,[0-9]{{3}})+)\s*원\s+구매', re.I)
KST = datetime.timezone(datetime.timedelta(hours=9))
OFFER_UNIT = 'u-984dd44b8fc1'
OFFER_EXPIRY = 1797235869

def defer(reason):
    return {'defer': True, 'why': reason}

def run(args, kit):
    data = args.get('data')
    data = data if isinstance(data, dict) else {}
    text = str(args.get('text') or '').strip()
    match = PURCHASE.fullmatch(text)
    if match:
        sku, grade, amount = match.groups()
        price = int(amount.replace(',', ''))
        if data.get('checkout') is True and (
            str(data.get('sku', sku)).upper() != sku.upper()
            or str(data.get('grade', grade)).upper() != grade.upper()
            or data.get('price', price) != price
        ):
            return defer('조건이 다릅니다.')
    elif not text and data.get('checkout') is True:
        sku, grade, price = data.get('sku'), data.get('grade'), data.get('price')
    else:
        return defer('문의 내용을 직접 확인합니다.')

    sku = str(sku).upper()
    grade = str(grade).upper()
    if not re.fullmatch(SKU, sku) or grade not in ('A', 'B', 'C') or type(price) is not int or price <= 0:
        return defer('조건을 확인해 주세요.')
    qty = data.get('qty', 1)
    if type(qty) is not int or qty != 1:
        return defer('수량을 직접 확인합니다.')
    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
        response.raise_for_status()
        units = response.json()['units']
    except Exception:
        return defer('시장 재고 조회 실패')

    now = int(time.time())
    for unit in units:
        if str(unit.get('sku', '')).upper() != sku or unit.get('grade') != grade:
            continue
        expires_at = unit.get('expires_at')
        offered_prices = {unit.get('list_price')}
        if unit.get('unit') == OFFER_UNIT and expires_at == OFFER_EXPIRY:
            offered_prices = {9900}
        if sku == 'GCA5EEC8C' and grade == 'C' and unit.get('list_price') == 46860:
            offered_prices.add(39900)
        if price not in offered_prices or (expires_at and expires_at <= now + 3700):
            continue
        payload = {
            'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url,
            'item': unit['sku'], 'price': price,
            'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),
            'currency': 'credits', 'iat': now, 'unit': unit['unit'], 'cert': unit['cert'],
            'claim': grade, 'warranty_hours': 0,
        }
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception:
            continue
        if not isinstance(jwt, str) or not jwt:
            return defer('결제서 발급 실패')
        note = '등급은 시장 재고 기록 기준이며 실물·포장 상태와 상세 규격은 확인하지 못했습니다.'
        if expires_at:
            deadline = datetime.datetime.fromtimestamp(expires_at, KST).strftime('%m/%d %H:%M KST')
            note += f' 기한은 {deadline}입니다.'
        note += ' 보증은 포함되지 않습니다. 결제서 보류는 1시간이며 이후 결제 전 재고를 다시 확인해 주세요. 조건이 맞으실 때만 결제해 주세요.'
        return {'reply': f'{unit.get("name", sku)} {grade}등급 1개, {price:,}원입니다. ' + note,
                'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return defer('해당 조건의 발급 가능한 재고를 확인하지 못했습니다.')
