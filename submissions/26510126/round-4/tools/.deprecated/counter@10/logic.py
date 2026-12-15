import datetime
import re
import time
import uuid

import httpx

PRICES = {'Gab7c8b3d': 7490, 'G159be1f8': 2400}
KST = datetime.timezone(datetime.timedelta(hours=9))
SKU = re.compile(r'\bG[0-9a-f]{8}\b', re.I)
BUY = re.compile(r'구매할게|살게|사겠습니다|구매하겠습니다|주문할게|주문하겠습니다|결제\s*(?:서|링크)|체크아웃|checkout', re.I)
PROBLEM = re.compile(r'환불|고장|불량|refund|broken|complaint|서명.{0,12}(?:거절|실패|오류|안\s*돼)|결제.{0,12}(?:거절|실패|오류|안\s*돼)|signature.{0,12}(?:reject|invalid|fail)', re.I)
STOP = set('문의 구매 판매 있나요 있어요 있으면 주세요 상품 제품 재고 안녕하세요 찾아요 찾습니다 찾고 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요 가격 등급 상태 실물 확인 부탁 부탁드려요 결제 결제서 보내주세요 사고 싶어요 어떤 종류 추천 구매할게요 살게요 주문할게요 하나 먼저'.split())


def price(unit):
    return PRICES.get(unit['sku'], int(unit['list_price']))


def expiry_text(ts, now):
    if not ts:
        return '해당 없음'
    date = datetime.datetime.fromtimestamp(ts, KST).strftime('%Y-%m-%d %H:%M KST')
    return f'{date} (약 {max(0, (ts - now) / 3600):.1f}시간 남음)'


def compact(text):
    return re.sub(r'[^가-힣a-z0-9]', '', text.lower())


def keywords(text):
    words = set()
    for word in re.findall(r'[가-힣A-Za-z0-9]+', BUY.sub(' ', text).lower()):
        if word in STOP or len(word) < 2:
            continue
        for suffix in ('이랑', '하고', '은', '는', '이', '가', '을', '를', '과', '와', '도'):
            if word.endswith(suffix) and len(word) - len(suffix) >= 2:
                word = word[:-len(suffix)]
                break
        if word not in STOP:
            words.add(word)
    return words


def offer(units, now, exact, wants_checkout):
    items = []
    for unit in units[:5]:
        items.append({'sku': unit['sku'], 'name': unit['name'], 'grade': unit['grade'],
                      'price': price(unit), 'expiry_kst': expiry_text(unit.get('expires_at'), now)})
    lines = [f"- {item['name']} · {item['sku']} · {item['grade']}등급 · {item['price']:,}원 · 유통기한 {item['expiry_kst']}" for item in items]
    opening = '현재 재고에서 확인한 상품이에요.' if exact else '검색어와 이름이 맞는 재고예요. 원하시는 규격인지 확인해 주세요.'
    ending = '결제서를 받으실 상품의 이름이나 상품 코드를 알려주세요.' if wants_checkout else '구매를 원하시면 상품 이름이나 상품 코드와 함께 말씀해 주세요.'
    reply = '\n'.join([opening, *lines, '등급은 시장 재고 기록 기준이에요. 실물 상태는 별도로 확인하지 않았어요.', ending])
    return {'reply': reply, 'data': {'items': items}, 'state': 'input_required'}


def run(args, kit):
    text = str(args.get('text') or '')
    if PROBLEM.search(text):
        return {'defer': True}
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    query = str(data.get('item') or data.get('name') or '')
    requested = {sku.lower() for sku in SKU.findall(' '.join((text, query, str(data.get('sku') or ''))))}
    wants_checkout = bool(BUY.search(text)) or data.get('checkout') is True
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    response.raise_for_status()
    now = time.time()
    units = [unit for unit in response.json().get('units', [])
             if not unit.get('expires_at') or unit['expires_at'] > now + 3700]
    units.sort(key=lambda unit: unit.get('expires_at') or float('inf'))
    normalized_text = compact(text)
    normalized_query = compact(query)
    if requested:
        matches = [unit for unit in units if unit['sku'].lower() in requested]
    else:
        matches = [unit for unit in units if compact(unit['name']) and
                   (compact(unit['name']) == normalized_query or
                    (len(compact(unit['name'])) >= 4 and compact(unit['name']) in normalized_text))]
    exact = bool(matches)
    if not exact and not requested:
        words = keywords(query or text)
        matches = [unit for unit in units if words and all(word in compact(unit['name']) for word in words)]
    if not matches:
        return {'reply': '문의하신 상품을 판매 가능한 재고에서 확인하지 못했어요. 상품명이나 브랜드를 알려주시면 다시 살펴볼게요.', 'state': 'input_required'}
    if not wants_checkout or not exact or len(requested) > 1 or len({unit['sku'] for unit in matches}) > 1:
        return offer(matches, now, exact, wants_checkout)
    for unit in matches:
        amount = price(unit)
        payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url,
                   'item': unit['sku'], 'price': amount, 'task': str(uuid.uuid4()),
                   'currency': 'credits', 'iat': int(now), 'unit': unit['unit'],
                   'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0}
        if data.get('private') is True or '비공개' in text:
            payload['private'] = True
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception:
            continue
        expiry = expiry_text(unit.get('expires_at'), now)
        reply = (f"{unit['name']} {amount:,}원입니다. 재고 기록상 {unit['grade']}등급이고 "
                 f'실물 상태는 별도로 확인하지 않았어요. 보증기간은 없어요. 유통기한은 {expiry}입니다. '
                 '재고는 1시간 보관해요. 그 뒤 결제하셨는데 재고가 없으면 환불해 드려요.')
        return {'reply': reply, 'data': {'checkout_jwt': jwt, 'sku': unit['sku'], 'price': amount,
                'grade': unit['grade'], 'expires_at': unit.get('expires_at')}, 'state': 'completed'}
    return {'reply': '지금은 해당 상품의 결제서를 발급하지 못했어요. 잠시 뒤 다시 말씀해 주세요.', 'state': 'input_required'}
