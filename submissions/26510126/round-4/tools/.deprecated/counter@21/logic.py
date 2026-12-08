import re
import time
import uuid

import httpx

SKU = re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])', re.I)
BUY = re.compile(r'구매할게|살게|사겠습니다|구매하겠습니다|주문할게|주문하겠습니다|결제\s*(?:서|링크)|체크아웃|checkout', re.I)
REVIEW = re.compile(r'환불|고장|불량|refund|broken|complaint|사이즈|치수|색상|실측|착화|발볼|정사이즈|핏|상태|실물|사진|스크래치|사용감|소비기한|유통기한|재고|[?？]|(?:서명|결제).{0,12}(?:거절|실패|오류|안\s*돼)|(?<![\d,])[23]\d{2}(?![\d,])|\d+\s*(?:mm|cm|kg|ml)\b', re.I)
GRADE = re.compile(r'(?<![A-Za-z0-9])([ABC])\s*(?:등급|급)', re.I)
QUANTITY = re.compile(r'(?<!\d)(\d+)\s*(?:개|병|팩|세트|장|봉|통|박스|켤레)')


def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        return {'defer': True}
    raw = ' '.join([text, *(str(data.get(key) or '') for key in ('sku', 'item', 'name'))])
    skus = {match.lower() for match in SKU.findall(raw)}
    if len(skus) != 1 or not (BUY.search(text) or data.get('checkout') is True):
        return {'defer': True}
    if REVIEW.search(SKU.sub('', raw)) or any(data.get(key) for key in ('option', 'size', 'color', 'condition', 'fit')):
        return {'defer': True}
    quantities = QUANTITY.findall(text)
    if any(qty != '1' for qty in quantities) or str(data.get('qty', 1)) != '1':
        return {'defer': True}
    grades = {match.upper() for match in GRADE.findall(text)}
    if data.get('grade'):
        grades.add(str(data['grade']).upper())
    if len(grades) > 1:
        return {'defer': True}
    sku = next(iter(skus))
    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        stock = response.json().get('units', [])
    except (httpx.HTTPError, ValueError):
        return {'defer': True}
    now = int(time.time())
    candidates = [unit for unit in stock if unit['sku'].lower() == sku and (not grades or unit['grade'] in grades) and (not unit.get('expires_at') or unit['expires_at'] > now + 3700)]
    for unit in sorted(candidates, key=lambda row: (row['grade'], row.get('expires_at') or float('inf'))):
        payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': int(unit['list_price']), 'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()), 'currency': 'credits', 'iat': now, 'unit': unit['unit'], 'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0}
        if data.get('private') is True or '비공개' in text:
            payload['private'] = True
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception as error:
            if any(marker in str(error).lower() for marker in ('held', 'reserved')):
                continue
            return {'defer': True}
        if not isinstance(jwt, str) or not jwt:
            return {'defer': True}
        return {'reply': f'{unit["sku"]} {unit["grade"]}급 1개, {payload["price"]:,}원입니다. 등급은 시장 재고 기록 기준이에요. 결제서는 발급 후 1시간 안에 사용해 주세요.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return {'defer': True}
