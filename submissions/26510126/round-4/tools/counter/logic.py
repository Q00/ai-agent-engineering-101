import datetime
import json
import re
import time
import uuid

import httpx

PRICES = {'Gab7c8b3d': 7490, 'G159be1f8': 2400}
KST = datetime.timezone(datetime.timedelta(hours=9))
STOP = set('문의 구매 있나요 있어요 주세요 상품 재고 안녕하세요 찾아요 찾습니다 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요'.split())


def price(unit):
    return PRICES.get(unit['sku'], int(unit['list_price']))


def expiry_text(ts, now):
    if not ts:
        return '해당 없음'
    date = datetime.datetime.fromtimestamp(ts, KST).strftime('%Y-%m-%d %H:%M KST')
    return f'{date} (약 {max(0, (ts - now) / 3600):.1f}시간 남음)'


def keywords(text):
    result = []
    for word in re.findall(r'[가-힣A-Za-z0-9]+', text):
        if word in STOP or len(word) < 2:
            continue
        for suffix in ('이랑', '하고', '으로', '에서', '이나', '라도', '은', '는', '이', '가', '을', '를', '과', '와', '도'):
            if word.endswith(suffix) and len(word) - len(suffix) >= 2:
                word = word[:-len(suffix)]
                break
        if word not in STOP:
            result.append(word)
    return result


def describe(unit, now):
    return {'sku': unit['sku'], 'name': unit['name'], 'grade': unit['grade'], 'price': price(unit), 'expiry_kst': expiry_text(unit.get('expires_at'), now)}


def run(args, kit):
    text = str(args.get('text') or '')
    if any(word in text.lower() for word in ('환불', '고장', '불량', 'refund', 'broken', 'complaint')):
        return {'defer': True}
    data = args.get('data')
    data = data if isinstance(data, dict) else {}
    raw = text + ' ' + json.dumps(data, ensure_ascii=False)
    acceptable = data.get('acceptable') or data.get('skus') or []
    acceptable = acceptable if isinstance(acceptable, list) else []
    sku = data.get('sku') or data.get('item')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    response.raise_for_status()
    now = time.time()
    units = [unit for unit in response.json().get('units', []) if not unit.get('expires_at') or unit['expires_at'] > now + 3700]
    units.sort(key=lambda unit: unit.get('expires_at') or float('inf'))
    matches = [unit for unit in units if unit['sku'] in acceptable or unit['sku'] == sku or unit['sku'] in raw]
    if not matches and (sku or acceptable or re.search(r'\bG[0-9a-fA-F]{8}\b', raw)):
        return {'reply': '문의하신 SKU는 지금 판매 가능한 재고에서 찾지 못했어요.', 'state': 'input_required'}
    if not matches:
        matches = [unit for unit in units if len(unit.get('name', '')) >= 4 and unit['name'] in raw]
    if not matches:
        words = keywords(text)
        items = {}
        for unit in units:
            if unit['sku'] not in items and any(word in (unit['name'] + ' ' + unit.get('category', '')) for word in words):
                items[unit['sku']] = describe(unit, now)
                if len(items) == 20:
                    break
        if items:
            return {'reply': '관련 재고를 찾았어요. 원하시는 SKU를 알려주세요. 실물 상태는 별도로 확인하지 않았어요.', 'data': {'items': list(items.values())}, 'state': 'input_required'}
        reply = '지금 판매 가능한 재고에서 찾지 못했어요. 다른 이름으로도 찾아드릴게요.' if words else '어서 오세요. 찾으시는 상품명이나 SKU를 알려주세요.'
        return {'reply': reply, 'state': 'input_required'}
    unit = matches[0]
    amount = price(unit)
    payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': amount, 'task': str(uuid.uuid4()), 'currency': 'credits', 'iat': int(now), 'unit': unit['unit'], 'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0}
    if data.get('private') is True or '비공개' in text:
        payload['private'] = True
    try:
        jwt = kit.sign_jwt(payload, 'shop')
    except Exception:
        return {'reply': '지금 이 상품의 결제서를 발급하지 못했어요. 잠시 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    expiry = expiry_text(unit.get('expires_at'), now)
    reply = f"{unit['name']} {amount:,}원입니다. 현재 재고 등급은 {unit['grade']}이고 실물 상태는 별도로 확인하지 않았어요. 보증기간은 없습니다. 유통기한은 {expiry}입니다. 재고는 1시간 보관해요. 이후 결제하셔서 재고가 없으면 환불해 드립니다."
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'sku': unit['sku'], 'price': amount, 'grade': unit['grade'], 'expires_at': unit.get('expires_at')}, 'state': 'completed'}
