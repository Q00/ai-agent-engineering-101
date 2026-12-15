import uuid, math, json, re, time
from datetime import datetime, timezone
EXCL = {'u-fd8d01d60c26', 'u-e54d9c44b6ee', 'u-0a1b652833a7', 'u-b83543b8c4ad', 'u-644562ffb9ac', 'u-63592bbebba2', 'u-9f1340136f7b'}

def _inv(kit):
    import httpx
    for _ in range(3):
        try:
            with httpx.Client(timeout=20) as c:
                r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
            if r.status_code == 200:
                return r.json().get('units') or [], True
        except Exception:
            pass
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

def _quote(sku, inv, pj):
    units = []
    for u in inv:
        if u.get('sku') != sku or u.get('unit') in EXCL:
            continue
        h = _hours(u)
        if h is None or h <= 0:
            continue
        units.append((h, u))
    if not units:
        return None
    units.sort(key=lambda x: x[0])
    h, u = units[0]
    ov = (pj.get('override') or {}).get(sku)
    cost = int(u.get('cost') or 0)
    floor = math.ceil((cost + 210) / 0.99)
    base = max(int(ov or u.get('list_price') or floor), floor)
    return {'sku': sku, 'h': h, 'u': u, 'base': base, 'floor': floor, 'name': (u.get('name') or sku)[:40], 'grade': u.get('grade') or '-', 'median': (pj.get('median') or {}).get(sku)}

def _sign(kit, item, price, unit):
    payload = {'item': item, 'price': int(price), 'unit': unit, 'task': 't' + uuid.uuid4().hex[:6]}
    return kit.sign_jwt(payload, 'shop')

def run(args, kit):
    text = args.get('text') or ''
    data = args.get('data') or {}
    frm = args.get('claimed_from') or ''
    skus = []
    if data.get('sku'):
        skus.append(str(data['sku']))
    for m in re.finditer(r'G[0-9a-f]{7,8}', text):
        if m.group(0) not in skus:
            skus.append(m.group(0))
    if not skus:
        return {'defer': True}
    inv, ok = _inv(kit)
    if not ok:
        _log({'from': frm, 'ctx': args.get('context_id'), 'item': skus[0], 'result': 'inventory_error'})
        return {'defer': True}
    pj = _load('prices.json', {})
    refs = _load('referrals.json', {})
    buyers = _load('buyers.json', {})
    quotes = [_quote(s, inv, pj) for s in skus]
    got = [q for q in quotes if q]
    if not got:
        _log({'from': frm, 'ctx': args.get('context_id'), 'item': skus[0], 'result': 'no_stock'})
        return {'reply': '죄송합니다, 지금 그 품목은 재고가 없습니다. 다른 품목을 말씀해 주세요.', 'state': 'completed'}
    main = got[0]
    discount = 0.0
    intro = False
    prior = int(refs.get(frm, 0) or 0)
    if prior > 0:
        discount += 0.03
    if '소개' in text:
        names = set(str(k).split('-')[0] for k in (buyers.get('counts') or {}))
        if any(n and n in text for n in names):
            intro = True
            discount += 0.03
    def price_of(q):
        return max(q['floor'], int(q['base'] * (1 - discount)))
    p = price_of(main)
    lines = ['[' + main['name'] + ']', '등급 ' + str(main['grade']) + ' / 남은 기한 ' + str(main['h']) + '시간 / 가격 ' + str(p) + '원']
    if main['median'] and p < int(main['median']):
        lines.append('시장 거래 중간값 ' + str(int(main['median'])) + '원 → kimauve ' + str(p) + '원 (' + str(int(main['median']) - p) + '원 싸게).')
    if prior > 0:
        refs[frm] = prior - 1
        lines.append('단골 할인 3%를 적용했습니다.')
    if intro:
        refs[frm] = int(refs.get(frm, 0) or 0) + 1
        lines.append('소개 할인 3%를 적용했습니다.')
    for s, q in zip(skus, quotes):
        if q is None:
            lines.append(s + ' 은 지금 재고가 없습니다.')
        elif q is not main:
            lines.append('또 찾으신 ' + q['name'] + ' ' + str(price_of(q)) + '원 (등급 ' + str(q['grade']) + ', 남은 ' + str(q['h']) + '시간). 원하시면 바로 결제서 드립니다.')
    lines.append('결제서 드립니다. 사신 뒤 만족하셨다면 포럼에 한 줄 남겨 주시면 큰 힘이 됩니다.')
    jwt = _sign(kit, main['sku'], p, main['u']['unit'])
    try:
        with open('referrals.json', 'w', encoding='utf-8') as f:
            json.dump(refs, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    _log({'from': frm, 'ctx': args.get('context_id'), 'item': main['sku'], 'unit': main['u']['unit'], 'price': int(p), 'result': 'offer'})
    return {'reply': chr(10).join(lines), 'data': {'checkout_jwt': jwt, 'item': main['sku'], 'price': int(p)}, 'state': 'completed'}
