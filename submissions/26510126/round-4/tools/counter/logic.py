import datetime
import json
import re
import time
import uuid

import httpx

PRICES = {'Gab7c8b3d': 7490, 'G159be1f8': 2400}
KST = datetime.timezone(datetime.timedelta(hours=9))
SKU = re.compile(r'\bG[0-9a-f]{8}\b', re.I)
STOP = set('문의 구매 판매 있나요 있어요 있으면 주세요 상품 제품 재고 안녕하세요 찾아요 찾습니다 찾고 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요 가격 등급 상태 실물 확인 부탁 결제 결제서 보내주세요 사고 싶어요 어떤 종류 추천'.split())
BUY = re.compile(r'구매할게|살게|사겠습니다|주문할게|결제서|체크아웃|checkout', re.I)


def price(unit):
    return PRICES.get(unit['sku'], int(unit['list_price']))


def expiry_text(ts, now):
    if not ts:
        return '해당 없음'
    date = datetime.datetime.fromtimestamp(ts, KST).strftime('%Y-%m-%d %H:%M KST')
    return f'{date} (약 {max(0, (ts - now) / 3600):.1f}시간 남음)'


def keywords(text):
    words = set()
    for word in re.findall(r'[가-힣A-Za-z0-9]+', text.lower()):
        if word in STOP or len(word) < 2:
            continue
        for suffix in ('이랑', '하고', '으로', '에서', '이나', '라도', '은', '는', '이', '가', '을', '를', '과', '와', '도'):
            if word.endswith(suffix) and len(word) - len(suffix) >= 2:
                word = word[:-len(suffix)]
                break
        if word not in STOP:
            words.add(word)
    return words


def match_score(unit, words):
    name = unit['name'].lower()
    category = unit.get('category', '').lower()
    return sum(2 if word in name else int(word in category) for word in words)


def describe(unit, now):
    return {'sku': unit['sku'], 'name': unit['name'], 'grade': unit['grade'],
            'price': price(unit), 'expiry_kst': expiry_text(unit.get('expires_at'), now)}


def offer(units, now):
    items = {}
    for unit in units:
        items.setdefault(unit['sku'], describe(unit, now))
    visible = list(items.values())[:5]
    lines = [f"- {item['name']} · {item['grade']}등급 · {item['price']:,}원 · 유통기한 {item['expiry_kst']}" for item in visible]
    ending = '구매를 원하시면 상품 이름과 함께 말씀해 주세요.'
    if len(items) > len(visible):
        ending = f'비슷한 상품이 {len(items) - len(visible)}종 더 있어요. 브랜드나 용량을 알려주시면 더 좁혀드릴게요.'
    reply = '\n'.join(['현재 재고에서 찾은 상품이에요.', *lines, '등급은 시장 재고 기록 기준이고 실물 상태는 별도로 확인하지 않았어요.', ending])
    return {'reply': reply, 'data': {'items': visible}, 'state': 'input_required'}


def run(args, kit):
    text = str(args.get('text') or '')
    if any(term in text.lower() for term in ('환불', '고장', '불량', 'refund', 'broken', 'complaint')):
        return {'defer': True}
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    raw = text + ' ' + json.dumps(data, ensure_ascii=False)
    requested = {sku.lower() for sku in SKU.findall(raw)}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    response.raise_for_status()
    now = time.time()
    units = [unit for unit in response.json().get('units', [])
             if not unit.get('expires_at') or unit['expires_at'] > now + 3700]
    units.sort(key=lambda unit: unit.get('expires_at') or float('inf'))
    if requested:
        matches = [unit for unit in units if unit['sku'].lower() in requested]
    else:
        matches = [unit for unit in units if len(unit['name']) >= 4 and unit['name'].lower() in raw.lower()]
    exact = bool(matches)
    if not exact and not requested:
        extra = ' '.join(str(data.get(field) or '') for field in ('item', 'name', 'category'))
        words = keywords(text + ' ' + extra)
        matches = [unit for unit in units if match_score(unit, words)]
        matches.sort(key=lambda unit: -match_score(unit, words))
    if not matches:
        reply = '지금 판매 가능한 재고에서 찾지 못했어요. 상품명이나 브랜드를 알려주시면 다시 찾아볼게요.'
        if not requested and not keywords(text) and not any(data.get(field) for field in ('item', 'name', 'category')):
            reply = '어서 오세요. 찾으시는 상품이나 품목을 말씀해 주세요.'
        return {'reply': reply, 'state': 'input_required'}
    if len({unit['sku'] for unit in matches}) > 1 or (not exact and not BUY.search(text)):
        return offer(matches, now)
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
        reply = (f"{unit['name']} {amount:,}원입니다. 현재 재고 등급은 {unit['grade']}이고 "
                 f'실물 상태는 별도로 확인하지 않았어요. 보증기간은 없습니다. 유통기한은 {expiry}입니다. '
                 '재고는 1시간 보관해요. 이후 결제하셔서 재고가 없으면 환불해 드립니다.')
        return {'reply': reply, 'data': {'checkout_jwt': jwt, 'sku': unit['sku'], 'price': amount,
                'grade': unit['grade'], 'expires_at': unit.get('expires_at')}, 'state': 'completed'}
    return {'reply': '지금은 해당 상품의 결제서를 발급하지 못했어요. 잠시 뒤 다시 말씀해 주세요.', 'state': 'input_required'}
