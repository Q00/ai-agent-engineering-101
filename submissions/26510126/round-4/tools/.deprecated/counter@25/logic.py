import re
import time
import uuid

import httpx

SKU = r'g[0-9a-f]{8}'


def run(args, kit):
    raw = args.get('data')
    data = raw if isinstance(raw, dict) else {}
    if data.get('checkout') is not True:
        text = str(args.get('text') or '').strip()
        match = re.fullmatch(rf'({SKU})\s+구매할게요[.!]?', text, re.IGNORECASE)
        if not match:
            return {'defer': True}
        data = dict(data, sku=match.group(1))
    sku = str(data.get('sku') or '').lower()
    if not re.fullmatch(SKU, sku):
        return {'defer': True}
    if type(data.get('qty', 1)) is not int or data.get('qty', 1) != 1:
        return {'defer': True}
    if any(data.get(key) not in (None, '') for key in ('option', 'size', 'color', 'condition', 'fit')):
        return {'defer': True}
    grade = str(data.get('grade') or '').upper()
    if grade and grade not in ('A', 'B', 'C'):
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
        reply = f"{unit['sku']} {unit['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요. 결제서는 1시간 안에 사용해 주세요."
        return {'reply': reply, 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return {'defer': True}
