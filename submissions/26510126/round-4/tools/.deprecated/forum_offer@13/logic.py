import datetime
import httpx

KST = datetime.timezone(datetime.timedelta(hours=9))

def offer_text(unit, kit):
    price = int(unit.get('list_price', 0))
    expiration = ''
    if unit.get('expires_at'):
        timestamp = datetime.datetime.fromtimestamp(unit['expires_at'], KST)
        expiration = f'유통기한 {timestamp:%Y-%m-%d %H:%M KST}. '
    card = kit.shop_url.rstrip('/') + '/.well-known/agent-card.json'
    return (f"안녕하세요, {kit.name} 가게입니다. {unit.get('name', '상품')} 1개, "
            f"SKU {unit.get('sku')}, 현재 재고 등급 {unit.get('grade', '미확인')}, 가격 {price:,}원입니다. "
            f"{expiration}실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 유통기한을 문의해 주세요. {card}")

def run(args, kit):
    thread = args.get('thread')
    if thread is not None and (type(thread) is not int or thread < 1):
        return {'error': 'thread must be a positive integer'}
    correction = args.get('correction')
    if correction is not None and not isinstance(correction, (str, bool)):
        return {'error': 'correction must be a boolean or a string'}
    text = correction if isinstance(correction, str) else args.get('text')
    if text is None and (thread is not None or correction is True):
        return {'error': 'correction or thread requires explicit text'}
    if text is None:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
        response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
        response.raise_for_status()
        inventory = response.json()
        inventory = inventory.get('result', inventory)
        inventory = inventory.get('/api/inventory', inventory)
        inventory = inventory.get('data', inventory)
        sku = args.get('sku')
        unit = next ( (u for u in inventory.get('units', []) if not sku or u.get('sku') == sku), None)
        if unit is None:
            return {'error': 'no suitable inventory'}
        text = offer_text(unit, kit)
    if not isinstance(text, str):
        return {'error': 'text must be a string'}
    if not text.strip():
        return {'error': 'text must not be empty'}
    if len(text) > 1000:
        return {'error': 'text exceeds 1000 characters'}
    payload = {'text': text}
    if thread is not None:
        payload['thread'] = thread
    if kit.testing:
        return payload
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.post(kit.market + '/api/forum', headers=headers, json=payload, timeout=20)
    return {'status': response.status_code, 'body': response.text, **payload}
