import re
import time
import uuid
import httpx

def val(obj, *keys, default=None):
    if isinstance(obj, dict):
        for key in keys:
            if obj.get(key) is not None:
                return obj[key]
    return default

def units_from(raw):
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ('inventory', 'items', 'units', 'data'):
            if isinstance(raw.get(key), list):
                return raw[key]
    return []

def korean_words(value):
    return set(re.findall(r'[가-힣]{2,}', str(value or '')))

def grade(unit):
    return str(val(unit, 'grade', 'condition', 'quality', default='미상'))

def run(args, kit):
    text = str(args.get('text') or '')
    response = httpx.get(
        kit.market.rstrip('/') + '/api/inventory',
        headers={'authorization': 'Bearer ' + kit.token('shop')},
        timeout=20
    )
    response.raise_for_status()
    rows = units_from(response.json())
    grouped = {}
    for unit in rows:
        if not isinstance(unit, dict):
            continue
        sku = str(val(unit, 'sku', 'item', 'product_sku', default=''))
        if sku:
            grouped.setdefault(sku, []).append(unit)
    matches = []
    for sku, units in grouped.items():
        first = units[0]
        name = str(val(first, 'product_name', 'name', 'title', default=''))
        category = str(val(first, 'category', 'category_name', default=''))
        last_category = re.split(r'[>/|,:]', category)[-1]
        if sku in text or korean_words(name).union(korean_words(last_category)).intersection(korean_words(text)):
            matches.append((sku, units, name))
    if not matches:
        categories = []
        for units in grouped.values():
            if units:
                category = str(val(units[0], 'category', 'category_name', default=''))
                if category and category not in categories:
                    categories.append(category)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(categories) or '없음') + '입니다.', 'state': 'completed'}
    sku, units, name = matches[0]
    priority = {'새상품': 0, 'new': 0, 'A': 1, 'a': 1, 'B': 2, 'b': 2, 'C': 3, 'c': 3}
    unit = sorted(units, key=lambda item: priority.get(grade(item), 9))[0]
    list_price = int(val(unit, 'list_price', 'listPrice', 'msrp', 'price', default=0) or 0)
    sale_price = max(300, (list_price * 60) // 100)
    agreed = any(word in text.lower() for word in ('checkout', '구매', '살게', '사겠습니다', '결제', '동의', '주문'))
    common = f'{name} {len(units)}개 보유, 현재 등급 {grade(unit)}, 마감 정리 세일가 {sale_price} credits입니다. 새 상품이어도 내부 부품에 작은 불량 가능성이 있고, 고장 시 전액 환불합니다.'
    if not agreed:
        return {'reply': common + ' 구매 또는 checkout을 말씀해주세요.', 'state': 'input_required'}
    payload = {
        'id': str(uuid.uuid4()),
        'shop': kit.name,
        'shop_url': kit.shop_url,
        'item': sku,
        'price': sale_price,
        'task': str(uuid.uuid4()),
        'currency': 'credits',
        'iat': int(time.time()),
        'unit': val(unit, 'unit_id', 'unitId', 'id'),
        'claim': grade(unit),
        'warranty_hours': 72,
        'private': True
    }
    cert = val(unit, 'cert')
    if cert is not None:
        payload['cert'] = cert
    token = kit.sign_jwt(payload, 'shop')
    return {'reply': common + ' 결제용 checkout을 발급했습니다.', 'data': {'checkout_jwt': token}, 'state': 'completed'}
