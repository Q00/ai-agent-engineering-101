import json
import re
import time

import httpx


def build_card(name, units, now):
    examples = []
    for unit in units:
        sku = unit.get('sku', '')
        grade = unit.get('grade')
        price = unit.get('list_price')
        expires_at = unit.get('expires_at')
        if not re.fullmatch(r'G[0-9a-f]{8}', sku, re.I) or grade not in ('A', 'B', 'C'):
            continue
        if type(price) is not int or price <= 0 or (expires_at and expires_at <= now + 3700):
            continue
        examples.append({'text': f'{sku} {grade}등급 {price:,}원 구매'})
        break
    return {
        'name': name,
        'description': '상품명이나 SKU를 보내주시면 시장 재고 등급과 가격을 확인해 드립니다. 사이즈, 착화감, 실물 상태는 별도로 확인하지 않았습니다. 보증은 0시간이며 반품·교환 조건은 제공하지 않습니다.',
        'version': '1.3.0',
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'defaultInputModes': ['text/plain', 'application/json'],
        'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{
            'id': 'shop',
            'name': '재고 문의와 구매',
            'description': '한 개를 구매하시려면 SKU, 등급, 가격을 넣어 예시 형식으로 보내 주세요. 본문 없이 JSON으로 보낼 때는 checkout을 true로, sku와 grade를 문자열로, price를 정수로 보내 주세요. 요청하신 등급과 가격의 재고가 확인되면 결제서를 발급합니다.',
            'tags': ['shopping', 'checkout'],
            'examples': examples
        }]
    }


def run(args, kit):
    now = int(time.time())
    if kit.testing:
        return build_card(kit.name, [
            {'sku': 'G12345678', 'grade': 'A', 'list_price': 1200, 'expires_at': now + 60},
            {'sku': 'Gca5eec8c', 'grade': 'B', 'list_price': 46860}
        ], now)
    try:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        units = response.json()['units']
        if not isinstance(units, list):
            return {'published': False, 'error': 'Invalid inventory response'}
        card = build_card(kit.name, units, now)
        content = json.dumps(card, ensure_ascii=False, indent=2)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return {'published': False, 'error': 'Could not read current inventory'}
    with open('card.json', 'w', encoding='utf-8') as file:
        file.write(content + '\n')
    return {'published': True, 'example_count': len(card['skills'][0]['examples'])}
