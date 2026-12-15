import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx

SKU = r'g[0-9a-f]{8}'
PRICE = r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)'
PURCHASE = re.compile(rf'({SKU})(?:\s+([ABC])\s*(?:등급|급))?(?:\s+({PRICE})\s*(?:원|credits)(?:에)?)?\s+구매할게요[.!]?', re.I)
KST = timezone(timedelta(hours=9))


def defer(why):
    return {'defer': True, 'why': why}


def run(args, kit):
    raw = args.get('data')
    data = dict(raw) if isinstance(raw, dict) else {}
    if data.get('checkout') is not True:
        match = PURCHASE.fullmatch(str(args.get('text') or '').strip())
        if not match:
            return defer('checkout:true가 없고 구매 문장 형식도 아닙니다.')
        sku, grade, price = match.groups()
        if data.get('sku') and str(data['sku']).lower() != sku.lower():
            return defer('문장의 SKU와 data.sku가 다릅니다.')
        data['sku'] = sku
        if grade:
            if data.get('grade') and str(data['grade']).upper() != grade.upper():
                return defer('문장의 등급과 data.grade가 다릅니다.')
            data['grade'] = grade
        if price:
            price = int(price.replace(',', ''))
            if 'price' in data and data['price'] != price:
                return defer('문장의 가격과 data.price가 다릅니다.')
            data['price'] = price

    sku = str(data.get('sku') or '').lower()
    if not re.fullmatch(SKU, sku):
        return defer('유효한 SKU가 없습니다.')
    qty = data.get('qty', 1)
    if type(qty) is not int or qty != 1:
        return defer('수량은 1개만 처리할 수 있습니다.')
    if any(data.get(key) not in (None, '') for key in ('option', 'size', 'color', 'condition', 'fit')):
        return defer('지원하지 않는 옵션이 지정되었습니다.')
    grade = str(data.get('grade') or '').upper()
    if grade and grade not in ('A', 'B', 'C'):
        return defer('등급은 A, B, C 중 하나여야 합니다.')
    price = data.get('price')
    if 'price' in data and (type(price) is not int or price <= 0):
        return defer('가격은 양의 정수 credits여야 합니다.')

    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        stock = response.json().get('units', [])
    except Exception:
        return defer('시장 재고를 조회하지 못했습니다.')

    now = int(time.time())
    candidates = [
        unit for unit in stock
        if str(unit.get('sku', '')).lower() == sku
        and unit.get('grade') in ('A', 'B', 'C')
        and (not grade or unit['grade'] == grade)
        and (price is None or unit.get('list_price') == price)
        and (not data.get('unit') or data['unit'] == unit.get('unit'))
        and (not unit.get('expires_at') or unit['expires_at'] > now + 3700)
    ]
    if not candidates:
        return defer('조건에 맞고 1시간 이상 유효한 재고가 없습니다.')

    for unit in sorted(candidates, key=lambda item: (item['grade'], item.get('expires_at') or float('inf'))):
        payload = {
            'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url,
            'item': unit['sku'], 'price': int(unit['list_price']),
            'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),
            'currency': 'credits', 'iat': now, 'unit': unit['unit'],
            'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0,
        }
        if data.get('private') is True:
            payload['private'] = True
        try:
            checkout = kit.sign_jwt(payload, 'shop')
        except Exception as exc:
            if any(word in str(exc).lower() for word in ('held', 'reserved')):
                continue
            return defer('재고는 확인됐지만 결제서 서명에 실패했습니다.')
        message = f"{unit['sku']} {unit['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요."
        if unit.get('expires_at'):
            expiry = datetime.fromtimestamp(unit['expires_at'], KST)
            message += f' 소비기한은 {expiry:%Y-%m-%d %H:%M} 한국시간입니다.'
        return {'reply': message + ' 결제서는 1시간 안에 사용해 주세요.', 'data': {'checkout_jwt': checkout}, 'state': 'completed'}
    return defer('조건에 맞는 재고가 모두 다른 결제서에 의해 일시 보류 중입니다.')
