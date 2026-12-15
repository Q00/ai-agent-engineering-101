import datetime, json, os, time, fcntl
import httpx
KST = datetime.timezone(datetime.timedelta(hours=9))

def offer_text(unit, kit):
    price = int(unit.get('list_price', 0))
    expiration = ''
    if unit.get('expires_at'):
        timestamp = datetime.datetime.fromtimestamp(unit['expires_at'], KST)
        expiration = f'유통기한 {timestamp:%Y-%m-%d %H:%M KST}. '
    card = kit.shop_url.rstrip('/') + '/.well-known/agent-card.json'
    return (f"안녕하세요, {kit.name} 가게입니다. {unit.get('name', '상품')} 1개, SKU {unit.get('sku')}, 현재 재고 등급 {unit.get('grade', '미확인')}, 가격 {price:,}원입니다. {expiration}실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 유통기한을 문의해 주세요. {card}")

def run(args, kit):
    thread = args.get('thread')
    if thread is not None and (type(thread) is not int or thread < 1): return {'error': 'thread must be a positive integer'}
    correction = args.get('correction')
    if correction is not None and not isinstance(correction, (str, bool)): return {'error': 'correction must be a boolean or a string'}
    text = correction if isinstance(correction, str) else args.get('text')
    if text is None and (thread is not None or correction is True): return {'error': 'correction or thread requires explicit text'}
    if text is None:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        response.raise_for_status()
        inventory = response.json()
        for key in ('result', '/api/inventory', 'data'): inventory = inventory.get(key, inventory)
        sku = args.get('sku')
        unit = next((u for u in inventory.get('units', []) if not sku or u.get('sku') == sku), None)
        if unit is None: return {'error': 'no suitable inventory'}
        text = offer_text(unit, kit)
    if not isinstance(text, str): return {'error': 'text must be a string'}
    if not text.strip(): return {'error': 'text must not be empty'}
    if len(text) > 1000: return {'error': 'text exceeds 1000 characters'}
    payload = {'text': text}
    if thread is not None: payload['thread'] = thread
    if kit.testing: return payload
    with open('forum_cooldown.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open('forum_cooldown.json') as f: until = float(json.load(f).get('until', 0))
        except (OSError, ValueError, TypeError, json.JSONDecodeError): until = 0
        now = time.time()
        if until > now:
            return {'status': 'cooldown', 'wait': int(until - now) + 1, 'retry_at': until, 'posted': False, **payload}
        try:
            response = httpx.post(kit.market + '/api/forum', headers={'authorization': 'Bearer ' + kit.token('shop')}, json=payload, timeout=20)
        except httpx.RequestError as e:
            return {'error': '게시 결과 불명확: 재시도 전 포럼에서 확인해 주세요.', 'detail': str(e), 'posted': 'unknown', **payload}
        now = time.time()
        if 200 <= response.status_code < 300:
            until = now + 302
        elif response.status_code == 429:
            try: wait = max(1, float(response.json().get('wait', 300)))
            except (ValueError, TypeError, AttributeError): wait = 300
            until = now + wait + 2
        else:
            return {'status': response.status_code, 'body': response.text, 'posted': False, **payload}
        with open('forum_cooldown.json', 'w') as f: json.dump({'until': until}, f)
        result = {'status': response.status_code, 'body': response.text, 'posted': response.status_code != 429, **payload}
        if response.status_code == 429: result.update({'wait': int(until-now)+1, 'retry_at': until})
        return result
