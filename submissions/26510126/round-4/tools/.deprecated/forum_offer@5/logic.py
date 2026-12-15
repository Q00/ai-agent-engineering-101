import datetime
import time

import httpx

PRICES = {'Gab7c8b3d': 7490, 'G159be1f8': 2400}
KST = datetime.timezone(datetime.timedelta(hours=9))


def offer_text(unit, kit):
    price = PRICES.get(unit['sku'], int(unit['list_price']))
    expiry = ''
    if unit.get('expires_at'):
        deadline = datetime.datetime.fromtimestamp(unit['expires_at'], KST)
        expiry = f'유통기한 {deadline:%Y-%m-%d %H:%M KST}. '
    return (
        f"안녕하세요, {kit.name} 가게입니다. {unit['name']} 1개, SKU {unit['sku']}, "
        f"현재 재고 등급 {unit['grade']}, 가격 {price:,}원입니다. {expiry}"
        '실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 유통기한을 문의해 주세요. '
        f"{kit.shop_url.rstrip('/')}/.well-known/agent-card.json"
    )


def run(args, kit):
    text = args.get('correction')
    if text:
        if not isinstance(text, str) or len(text) > 1000:
            return {'error': 'correction must be a string of at most 1000 characters'}
    else:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
        response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
        response.raise_for_status()
        cutoff = time.time() + 3700
        sku = args.get('sku')
        units = [
            unit for unit in response.json().get('units', [])
            if (not sku or unit['sku'] == sku)
            and (not unit.get('expires_at') or unit['expires_at'] > cutoff)
        ]
        if not units:
            return {'error': 'no suitable inventory'}
        unit = min(units, key=lambda unit: unit.get('expires_at') or float('inf'))
        text = offer_text(unit, kit)
    if kit.testing:
        return {'text': text}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.post(kit.market + '/api/forum', headers=headers, json={'text': text}, timeout=20)
    return {'status': response.status_code, 'body': response.text, 'text': text}
