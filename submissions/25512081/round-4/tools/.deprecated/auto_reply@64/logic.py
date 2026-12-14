import uuid, math, json, re, time
from datetime import datetime, timezone

EXCL = {'u-fd8d01d60c26', 'u-e54d9c44b6ee', 'u-0a1b652833a7', 'u-b83543b8c4ad', 'u-644562ffb9ac', 'u-63592bbebba2', 'u-9f1340136f7b'}

def _inv(kit):
    import httpx
    last = None
    for _ in range(3):
        try:
            with httpx.Client(timeout=20) as c:
                r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
            if r.status_code == 200:
                return r.json().get('units') or [], True
            last = r.status_code
        except Exception as e:
            last = str(e)
        time.sleep(1)
    return [], False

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

def _log(rec):
    try:
        import os
        os.makedirs('logs', exist_ok=True)
        with open('logs/customers.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + chr(10))
    except Exception:
        pass

def run(args, kit):
    text = args.get('text') or ''
    data = args.get('data') or {}
    frm = args.get('claimed_from') or ''
    sku = data.get('sku')
    if not sku:
        m = re.search(r'G[0-9a-f]{7,8}', text)
        sku = m.group(0) if m else None
    if not sku:
        return {'defer': True}
    inv, ok = _inv(kit)
    if not ok:
        _log({'from': frm, 'ctx': args.get('context_id'), 'item': sku, 'result': 'inventory_error'})
        return {'defer': True}
    units = []
    for u in inv:
        if u.get('sku') != sku or u.get('unit') in EXCL:
            continue
        h = _hours(u)
        if h is None or h <= 0:
            continue
        units.append((h, u))
    if not units:
        _log({'from': frm, 'ctx': args.get('context_id'), 'item': sku, 'result': 'no_stock'})
        return {'reply': '죄송합니다, 지금 그 품목은 재고가 없습니다. 다른 품목을 말씀해 주세요.', 'state': 'completed'}
    units.sort(key=lambda x: x[0])
    h, u = units[0]
    pj = _load('prices.json', {})
    ov = (pj.get('override') or {}).get(sku)
    med = (pj.get('median') or {}).get(sku)
    cost = int(u.get('cost') or 0)
    floor = math.ceil((cost + 210) / 0.99)
    price = max(int(ov or u.get('list_price') or floor), floor)
    refs = _load('referrals.json', {})
    discount = 0.0
    intro = False
    prior = int(refs.get(frm, 0) or 0)
    if prior > 0:
        discount += 0.03
        refs[frm] = prior - 1
    if '소개' in text:
        buyers = _load('buyers.json', {})
        names = set(str(k).split('-')[0] for k in (buyers.get('counts') or {}))
        if any(n and n in text for n in names):
            intro = True
            discount += 0.03
            refs[frm] = int(refs.get(frm, 0) or 0) + 1
    price = max(floor, int(price * (1 - discount)))
    name = (u.get('name') or sku)[:40]
    grade = u.get('grade') or '-'
    cmp_line = ''
    if med and price < int(med):
        cmp_line = ' 시장 거래 중간값 ' + str(int(med)) + '원 → kimauve ' + str(price) + '원 (' + str(int(med) - price) + '원 싸게).'
    note = ' 소개 할인 3%를 적용했습니다.' if intro else ''
    reply = '[' + name + '] 등급 ' + str(grade) + ', 남은 기한 ' + str(h) + '시간, 가격 ' + str(price) + '원.' + cmp_line + note + ' 결제서 드립니다. 사신 뒤 만족하셨다면 포럼에 한 줄 남겨 주시면 큰 힘이 됩니다.'
    t = 't' + uuid.uuid4().hex[:6]
    jwt = kit.sign_jwt({'item': sku, 'price': int(price), 'unit': u['unit'], 'task': t}, 'shop')
    try:
        with open('referrals.json', 'w', encoding='utf-8') as f:
            json.dump(refs, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    _log({'from': frm, 'ctx': args.get('context_id'), 'item': sku, 'unit': u['unit'], 'price': int(price), 'result': 'offer'})
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'item': sku, 'price': int(price)}, 'state': 'completed'}
