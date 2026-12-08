import time, uuid
import httpx


def _walk(x, out):
    if isinstance(x, dict):
        if isinstance(x.get('unit'), str) and x.get('sku'):
            out.append(x)
        for v in x.values():
            _walk(v, out)
    elif isinstance(x, list):
        for v in x:
            _walk(v, out)


def run(args, kit):
    card = args.get('card_url'); sku = args.get('sku')
    grade = (args.get('grade') or '').upper(); price = args.get('price')
    if not card or not sku or grade not in ('A', 'B', 'C') or not isinstance(price, int) or price <= 0:
        return {'ok': False, 'error': 'bad_args'}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=30) as c:
        r = c.get(kit.market + '/api/inventory', headers=headers)
    if r.status_code != 200:
        return {'ok': False, 'error': 'inventory_http', 'status': r.status_code}
    units = []; _walk(r.json(), units)
    want = args.get('unit')
    cands = [u for u in units if u.get('sku') == sku and (u.get('grade') or grade) == grade]
    if want:
        cands = [u for u in cands if u.get('unit') == want]
    if not cands:
        return {'ok': False, 'error': 'no_unit', 'sku': sku, 'grade': grade, 'want': want}
    cands.sort(key=lambda u: u.get('remaining_shelf_seconds') or 10 ** 9)
    item = cands[0]
    task = args.get('task') or ('a2a-' + uuid.uuid4().hex[:10])
    payload = {'id': 'checkout-' + uuid.uuid4().hex, 'shop': getattr(kit, 'name', 'dariaklt'),
               'shop_url': getattr(kit, 'shop_url', ''), 'item': sku, 'price': price, 'task': task,
               'currency': 'credits', 'iat': int(time.time()), 'unit': item['unit'], 'claim': grade}
    cert = item.get('cert') or item.get('certificate') or item.get('unit_cert')
    if cert:
        payload['cert'] = cert
    jwt = kit.sign_jwt(payload, 'shop')
    text = args.get('text') or ('%s %s등급 1개 %d크레딧 서명 결제서입니다. 그대로 결제하시면 됩니다.' % (sku, grade, price))
    base = card.split('/.well-known')[0]
    body = {'jsonrpc': '2.0', 'id': uuid.uuid4().hex, 'method': 'message/send',
            'params': {'message': {'role': 'user', 'messageId': uuid.uuid4().hex, 'parts': [
                {'kind': 'text', 'text': text},
                {'kind': 'data', 'data': {'checkout_jwt': jwt, 'item': sku, 'price': price, 'claim': grade}}]}}}
    try:
        with httpx.Client(timeout=30) as c:
            r2 = c.post(base + '/', json=body, headers={'content-type': 'application/json'})
            st = r2.status_code
            try:
                j = r2.json()
            except Exception:
                j = {'raw': r2.text[:300]}
    except Exception as e:
        return {'ok': False, 'error': type(e).__name__ + ': ' + str(e)[:200], 'checkout_jwt': jwt, 'unit': item['unit']}
    reply = None
    try:
        reply = ' '.join(p.get('text', '') for p in j['result']['message']['parts'] if p.get('kind') == 'text')[:600]
    except Exception:
        reply = str(j)[:400]
    return {'ok': st in (200, 201, 202), 'status': st, 'reply': reply, 'unit': item['unit'], 'price': price, 'task': task}
