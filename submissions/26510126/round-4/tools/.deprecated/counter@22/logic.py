import time
import uuid
import httpx

SKU_CHARS = set('0123456789abcdef')

def valid_sku(value):
    s = str(value or '')
    return len(s) == 9 and s[0].lower() == 'g' and all(c.lower() in SKU_CHARS for c in s[1:])

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict) or data.get('checkout') is not True:
        return {'defer': True}
    sku = str(data.get('sku') or '').lower()
    if not valid_sku(sku):
        return {'defer': True}
    if data.get('qty', 1) != 1 or any(data.get(k) not in (None, '', 1) for k in ('option','size','color','condition','fit')):
        return {'defer': True}
    grade = str(data.get('grade') or '').upper()
    if grade and grade not in ('A','B','C'):
        return {'defer': True}
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        stock = r.json().get('units', [])
    except (httpx.HTTPError, ValueError, TypeError):
        return {'defer': True}
    now = int(time.time())
    candidates = [u for u in stock if str(u.get('sku','')).lower() == sku and (not grade or str(u.get('grade','')).upper() == grade) and (not u.get('expires_at') or u['expires_at'] > now + 3700)]
    for unit in sorted(candidates, key=lambda u: (str(u.get('grade','')), u.get('expires_at') or float('inf'))):
        payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': int(unit['list_price']), 'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()), 'currency': 'credits', 'iat': now, 'unit': unit['unit'], 'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0}
        if data.get('private') is True:
            payload['private'] = True
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception as e:
            if any(x in str(e).lower() for x in ('held','reserved')):
                continue
            return {'defer': True}
        return {'reply': f"{unit['sku']} {unit['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요. 결제서는 1시간 안에 사용해 주세요.", 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return {'defer': True}
