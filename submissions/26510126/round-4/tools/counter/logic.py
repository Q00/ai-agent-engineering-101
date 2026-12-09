import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx

SKU = r'g[0-9a-f]{8}'
PRICE = r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)'
PURCHASE = re.compile(rf'({SKU})(?:\s+([ABC])\s*(?:등급|급))?(?:\s+({PRICE})\s*(?:원|credits)(?:에)?)?\s+구매할게요[.!]?', re.IGNORECASE)
KST = timezone(timedelta(hours=9))


def run(args, kit):
    raw = args.get('data')
    data = dict(raw) if isinstance(raw, dict) else {}
    if data.get('checkout') is not True:
        match = PURCHASE.fullmatch(str(args.get('text') or '').strip())
        if not match:
            return {'defer': True}
        sku, grade, price = match.groups()
        if data.get('sku') and str(data['sku']).lower() != sku.lower():
            return {'defer': True}
        data['sku'] = sku
        if grade:
            if data.get('grade') and str(data['grade']).upper() != grade.upper():
                return {'defer': True}
            data['grade'] = grade
        if price:
            accepted_price = int(price.replace(',', ''))
            if 'price' in data and data['price'] != accepted_price:
                return {'defer': True}
            data['price'] = accepted_price
    sku = str(data.get('sku') or '').lower()
    if not re.fullmatch(SKU, sku):
        return {'defer': True}
    qty = data.get('qty', 1)
    if type(qty) is not int or qty != 1:
        return {'defer': True}
    if any(data.get(key) not in (None, '') for key in ('option', 'size', 'color', 'condition', 'fit')):
        return {'defer': True}
    grade = str(data.get('grade') or '').upper()
    if grade and grade not in ('A', 'B', 'C'):
        return {'defer': True}
    price = data.get('price')
    if 'price' in data and (type(price) is not int or price <= 0):
        return {'defer': True}
    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        stock = response.json().get('units', [])
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return {'defer': True}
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
    for unit in sorted(candidates, key=lambda unit: (unit['grade'], unit.get('expires_at') or float('inf'))):
        payload = {
            'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url,
            'item': unit['sku'], 'price': int(unit['list_price']),
            'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),
            'currency': 'credits', 'iat': now, 'unit': unit['unit'], 'cert': unit['cert'],
            'claim': unit['grade'], 'warranty_hours': 0,
        }
        if data.get('private') is True:
            payload['private'] = True
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception as error:
            if any(word in str(error).lower() for word in ('held', 'reserved')):
                continue
            return {'defer': True}
        reply = f"{unit['sku']} {unit['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요."
        if unit.get('expires_at'):
            expires = datetime.fromtimestamp(unit['expires_at'], KST)
            reply += f' 소비기한은 {expires:%Y-%m-%d %H:%M} 한국시간입니다.'
        reply += ' 결제서는 1시간 안에 사용해 주세요.'
        return {'reply': reply, 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return {'defer': True}
