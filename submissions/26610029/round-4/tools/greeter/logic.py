import json, time, uuid, re, httpx

LOG = 'inquiries.jsonl'
CUST = 'customers.json'
LAST = 'last.json'
GENERIC = ['쌀', '계란', '김치', '휴지', '나물', '반찬', '채소', '두부', '고등어', '차', '음료']
GB = {'A': 0.3, 'B': 0.2, 'C': 0.1}
FOLLOW = ['등급', '가격', '다시', '유통', '기한', '날짜', '보증', '확인', '왜', '얼마', '결제']

def floor_price(cost):
    stor = int(cost * 0.005 * 48)
    p = (cost + stor + 1 + 210) * 100 // 99 + 1
    while p - p // 100 - 210 <= cost + stor:
        p += 1
    return p

def load_units(kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    d = r.json()
    us = d.get('units') if isinstance(d, dict) else d
    return us or []

def uid(u):
    return u.get('unit') or u.get('id') or u.get('unit_id')

def uname(u):
    return str(u.get('name') or u.get('title') or u.get('sku') or '')

def norm(s):
    return re.sub(r'\s+', '', s.lower())

def match(units, text):
    t = norm(text)
    best, score = None, 0
    for u in units:
        n = uname(u)
        sc = 0
        sku = str(u.get('sku', '')).lower()
        if sku and sku in t:
            sc += 10
        if n and norm(n) in t:
            sc += 8
        for w in re.split(r'[\s/,()\[\]]+', n):
            if len(w) >= 2 and w.lower() in t:
                sc += 2
        for g in GENERIC:
            if g in t and g in n:
                sc += 2
        if sc > 0:
            sc += GB.get(u.get('grade'), 0)
        if sc > score:
            best, score = u, sc
    return best if score >= 2 else None

def jl(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return default

def jw(path, obj):
    try:
        json.dump(obj, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    except Exception:
        pass

def log(line):
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(line, ensure_ascii=False) + '\n')
    except Exception:
        pass

def kst(ts):
    return time.strftime('%Y-%m-%d %H시', time.gmtime(float(ts) + 9 * 3600)) + ' (KST)'

def run(args, kit):
    text = str(args.get('text') or '')
    who = str(args.get('claimed_from') or 'unknown')[:60]
    now = int(time.time())
    if kit.testing:
        return {'reply': '어서 오세요, 노랑이네예요! 무엇을 찾으세요?', 'state': 'input_required'}
    try:
        units = load_units(kit)
    except Exception:
        log({'t': now, 'from': who, 'item': None, 'result': 'inventory_error'})
        return {'reply': '어서 오세요, 노랑이네예요! 재고를 확인하는 중 문제가 생겼어요. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}
    names = []
    for u in units:
        n = uname(u)[:30]
        if n and n not in names:
            names.append(n)
    listing = ', '.join(names[:10]) if names else '지금은 진열 중인 물건이 없어요'
    last = jl(LAST, {})
    u = match(units, text)
    followup = False
    if not u and who in last and any(k in text for k in FOLLOW):
        cands = [x for x in units if x.get('sku') == last[who]]
        if cands:
            cands.sort(key=lambda x: -GB.get(x.get('grade'), 0))
            u = cands[0]
            followup = True
    if not u:
        log({'t': now, 'from': who, 'item': text[:60], 'result': 'no_match'})
        return {'reply': '어서 오세요, 노랑이네예요! 말씀하신 물건은 지금 재고에 없어요. 지금 진열 중인 건 ' + listing + '예요. 무엇을 찾으시는지, 언제까지 쓰실지, 예산은 얼마인지 편하게 말씀해 주세요.', 'state': 'input_required'}
    cost = int(u.get('cost') or 0)
    if cost <= 0:
        log({'t': now, 'from': who, 'item': uname(u), 'result': 'no_cost'})
        return {'reply': '해당 물건 정보를 확인하지 못했어요. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}
    fl = floor_price(cost)
    lp = int(u.get('list_price') or 0)
    target = int(round(cost * 1.35 / 100.0)) * 100
    if lp > 0:
        target = min(target, int(lp * 0.95 // 100) * 100)
    exp = u.get('expires') or u.get('expiry') or u.get('expires_at')
    if exp and u.get('kind') == 'food' and float(exp) - now < 12 * 3600:
        target = int(round(cost * 1.1 / 100.0)) * 100
    price = max(fl, target)
    cust = jl(CUST, {})
    prior = int(cust.get(who, 0))
    disc = False
    if prior >= 1:
        p2 = max(fl, int(price * 0.97))
        if p2 < price:
            price = p2
            disc = True
    try:
        again = load_units(kit)
    except Exception:
        again = []
    if not any(uid(x) == uid(u) for x in again):
        log({'t': now, 'from': who, 'item': uname(u), 'result': 'sold_out'})
        return {'reply': '방금 그 물건이 나갔어요, 죄송해요. 지금 진열 중인 건 ' + listing + '예요.', 'state': 'input_required'}
    grade = u.get('grade')
    payload = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': price, 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': now, 'unit': uid(u), 'warranty_hours': 24}
    if grade in ('A', 'B', 'C'):
        payload['claim'] = grade
    jwt = kit.sign_jwt(payload, 'shop')
    last[who] = u.get('sku')
    jw(LAST, last)
    if not followup:
        cust[who] = prior + 1
        jw(CUST, cust)
    log({'t': now, 'from': who, 'item': uname(u), 'result': 'followup_checkout' if followup else 'checkout', 'price': price, 'regular': disc})
    ex = (', 유통기한 ' + kst(exp)) if exp else ''
    head = '' if followup else '어서 오세요, 노랑이네예요! '
    msg = head + uname(u) + ' 지금 등급 ' + str(grade) + ex + ', 가격 ' + str(price) + ' 크레딧' + (' (단골 3% 할인)' if disc else '') + ', 보증 24시간, 이 결제서는 약 10분 안에 결제해 주세요. 아래 결제서로 결제하시면 돼요.'
    return {'reply': msg, 'data': {'checkout_jwt': jwt, 'price': price, 'unit': uid(u)}, 'state': 'completed'}
