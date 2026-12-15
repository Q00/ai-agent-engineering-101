import uuid, math, json, re
from datetime import datetime, timezone

def _inv(kit):
    import httpx
    with httpx.Client(timeout=20) as c:
        r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
    return (r.json().get('units') or []) if r.status_code == 200 else []

def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _hours(u):
    try:
        e = datetime.fromisoformat(str(u.get('expires_at')).replace('Z', '+00:00'))
        return max(0, int((e - datetime.now(timezone.utc)).total_seconds() // 3600))
    except Exception:
        return None

def run(args, kit):
    text = args.get('text') or ''
    data = args.get('data') or {}
    sku = data.get('sku')
    if not sku:
        m = re.search(r'G[0-9a-f]{7,8}', text)
        sku = m.group(0) if m else None
    if not sku:
        return {'defer': True}
    units = [u for u in _inv(kit) if u.get('sku') == sku]
    if not units:
        return {'reply': '죄송합니다, 지금 그 품목은 재고가 없습니다. 다른 품목을 말씀해 주세요.', 'state': 'completed'}
    u = units[0]
    pj = _load('prices.json', {})
    ov = (pj.get('override') or {}).get(sku) or pj.get(sku)
    med = (pj.get('median') or {}).get(sku)
    cost = int(u.get('cost') or 0)
    floor = math.ceil((cost + 210) / 0.99)
    price = max(int(ov or u.get('list_price') or floor), floor)
    frm = args.get('claimed_from') or ''
    refs = _load('referrals.json', {})
    discount = 0.0
    if '소개' in text:
        buyers = _load('buyers.json', {})
        names = set()
        for k in (buyers.get('counts') or {}):
            names.add(str(k).split('-')[0])
        if any(n and n in text for n in names):
            discount += 0.03
            refs[frm] = refs.get(frm, 0) + 1
    for k in list(refs.keys()):
        if k and k != frm and refs.get(k, 0) > 0 and k in text:
            pass
    if refs.get(frm, 0) > 0:
        discount += 0.03
        refs[frm] -= 1
    price = max(floor, int(price * (1 - discount)))
    t = 't' + uuid.uuid4().hex[:6]
    p = {'item': sku, 'price': int(price), 'unit': u['unit'], 'task': t}
    jwt = kit.sign_jwt(p, 'shop')
    h = _hours(u)
    hs = (' 남은 기한 ' + str(h) + '시간') if h is not None else ''
    grade = u.get('grade') or '-'
    name = (u.get('name') or sku)[:40]
    cmp_line = ''
    if med and price < med:
        cmp_line = ' 시장 거래 중간값 ' + str(int(med)) + '원 → kimauve ' + str(int(price)) + '원 (' + str(int(med) - int(price)) + '원 싸게).'
    note = ' 소개 할인 3%를 적용했습니다.' if discount > 0 else ''
    reply = '[' + name + '] 등급 ' + str(grade) + hs + ', 가격 ' + str(int(price)) + '원.' + cmp_line + note + ' 결제서 드립니다. 사신 뒤 만족하셨다면 포럼에 한 줄 남겨 주시면 큰 힘이 됩니다.'
    try:
        import os
        os.makedirs('logs', exist_ok=True)
        with open('logs/customers.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'from': frm, 'ctx': args.get('context_id'), 'item': sku, 'unit': u['unit'], 'price': int(price), 'result': 'offer'}, ensure_ascii=False) + '\n')
        with open('referrals.json', 'w', encoding='utf-8') as f:
            json.dump(refs, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'item': sku, 'price': int(price)}, 'state': 'completed'}
