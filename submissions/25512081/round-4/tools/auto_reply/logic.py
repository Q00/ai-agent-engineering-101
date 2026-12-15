import json, os, re, time, uuid, math
import httpx

KINDS = ['계란', '쌀', '김치', '생수', '스파게티', '차', '나물', '시금치', '부추', '사과', '두부', '쌈채소', '채소', '우유', '요거트', '생선', '고등어', '라면', '과일', '커피', '휴지', '화장지', '티슈', '칼국수', '국수', '멸치', '고구마', '과자', '둥굴레', '보리차']
ALIAS = {'과일': ['사과', '배', '귤'], '채소': ['시금치', '부추', '쌈채소'], '물': ['생수'], '휴지': ['크리넥스'], '화장지': ['크리넥스'], '티슈': ['크리넥스'], '국수': ['칼국수'], '과자': ['고구마']}
GENERIC = {'세트', '개입', '국산', '무료', '배송', '상품', 'kg', 'ml', 'pack', 'set'}
NOEXP = 100000.0

def _load(name, default):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save(kit, name, obj):
    if kit.testing:
        return
    try:
        tmp = name + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, name)
    except Exception:
        pass

def _hours(u, now):
    e = float(u.get('expires_at') or 0)
    if e <= 0:
        return NOEXP
    return (e - now) / 3600.0

def _price(u, pr, now):
    cost = int(u.get('cost') or 0)
    lp = int(u.get('list_price') or 0)
    g = u.get('grade') or 'C'
    h = _hours(u, now)
    if h > 48:
        fl = math.ceil((cost + 210) / 0.99) + 100
        t = (pr.get('override') or {}).get(u.get('sku')) or int(lp * pr.get(g, 0.6))
        return max(int(t), fl), fl, h
    fl = math.ceil((cost + 210) / 0.99) + 1
    if h >= 24:
        t = int(lp * pr.get('C', 0.57) * 0.9)
    else:
        t = max(int(lp * 0.35), 400)
    return max(t, fl), fl, h

def _wanted(text, data):
    skus = re.findall(r'G[0-9a-f]{8}', text)
    if isinstance(data, dict):
        if data.get('sku'):
            skus.append(str(data['sku']))
        for s in data.get('acceptable') or []:
            skus.append(str(s))
    words = [k for k in KINDS if k in text]
    for k, v in ALIAS.items():
        if k in text:
            words += v
    return skus, words

def _tokens(name):
    out = []
    for t in re.findall(r'[가-힣A-Za-z]{2,}', name or ''):
        if t in GENERIC or t.lower() in GENERIC:
            continue
        out.append(t)
    return out

def _fetch(kit):
    with httpx.Client(timeout=20) as c:
        r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
    return (r.json().get('units') or []) if r.status_code == 200 else []

def _sign(kit, u, price):
    t = 't' + uuid.uuid4().hex[:6]
    p = {'item': u['sku'], 'price': int(price), 'unit': u['unit'], 'task': t}
    return kit.sign_jwt(p, 'shop'), p

def _log(kit, rec):
    if kit.testing:
        return
    try:
        os.makedirs('logs', exist_ok=True)
        with open('logs/customers.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + chr(10))
    except Exception:
        pass

def _htxt(h):
    return '기한 없음(장기 보관)' if h >= NOEXP - 1 else '남은 유통기한 약 %d시간' % int(h)

def _money(n):
    return format(int(n), ',')

def run(args, kit):
    text = args.get('text') or ''
    data = args.get('data') or {}
    ctx = args.get('context_id') or ''
    frm = str(args.get('claimed_from') or '')
    now = time.time()
    pr = args.get('_prices')
    if pr is None:
        pr = _load('prices.json', {}) or {}
    med = pr.get('median') or {}
    res = {} if kit.testing else (_load('reserve.json', {}) or {})
    res = {k: v for k, v in res.items() if isinstance(v, (int, float)) and v > now}
    units = args.get('_units')
    if units is None:
        units = _fetch(kit)
    units = [u for u in units if float(u.get('expires_at') or 0) <= 0 or float(u.get('expires_at') or 0) - now > 600]
    bj = args.get('_buyers')
    if bj is None:
        bj = (_load('buyers.json', {}) or {}).get('counts') or {}
    try:
        nbuy = int(bj.get(frm, 0)) if frm else 0
    except Exception:
        nbuy = 0
    ref = args.get('_referrals')
    if ref is None:
        ref = _load('referrals.json', {}) or {}
    referred = '소개' in text and any(str(k) and str(k) in text for k in bj.keys())
    refpay = bool(frm) and int(ref.get(frm, 0) or 0) > 0 and not referred
    again = bool(re.search(r'grade|null|등급.*(비어|없)|다시|재발급|새로|보장|빠듯', text, re.I))
    bargain = bool(re.search(r'흥정|깎|할인|네고|싸게', text))
    skus, words = _wanted(text, data)
    low = text.lower()
    hits = []
    seen = set()
    for u in sorted(units, key=lambda x: -float(x.get('expires_at') or 0)):
        if u['unit'] in res:
            continue
        nm = u.get('name') or ''
        hit = u['sku'] in skus or any(w in nm for w in words)
        if not hit:
            for t in _tokens(nm):
                if t in text or t.lower() in low:
                    hit = True
                    break
        if hit and u['sku'] not in seen:
            seen.add(u['sku'])
            hits.append(u)
    hits.sort(key=lambda x: (0 if x['sku'] in skus else 1, -sum(1 for t in _tokens(x.get('name') or '') if t in text or t.lower() in low)))
    if not hits:
        _log(kit, {'from': frm, 'ctx': ctx, 'text': text, 'data': data, 'result': 'no_match', 'ts': int(now)})
        names = sorted({(u.get('name') or '')[:24] for u in units})[:8]
        return {'reply': '말씀하신 물건은 지금 재고에 없습니다. 있는 물건: ' + ', '.join(names), 'state': 'completed'}
    u = hits[0]
    others = [(x.get('name') or '')[:24] for x in hits[1:4]]
    p0, fl, h = _price(u, pr, now)
    f = 1.0
    if (bargain or nbuy >= 1 or referred) and not again:
        f *= 0.97
    if referred and not again:
        f *= 0.97
    if refpay and not again:
        f *= 0.97
    p = max(int(p0 * f), fl) if f < 1 else p0
    refapplied = (referred or refpay) and not again
    g = u.get('grade') or (u.get('cert') or {}).get('grade') or 'C'
    jwt, pay = _sign(kit, u, p)
    res[u['unit']] = now + 300
    _save(kit, 'reserve.json', res)
    if referred and not again and frm:
        ref[frm] = int(ref.get(frm, 0) or 0) + 1
    if referred and not again:
        _save(kit, 'referrals.json', ref)
    name = (u.get('name') or u['sku'])[:40]
    lines = [name + ' | 등급 ' + g + ' | ' + _htxt(h) + ' | ' + _money(p) + '원']
    m = int(med.get(u['sku']) or 0)
    if m and p < m:
        lines.append('시장 거래 중간값 ' + _money(m) + '원 → kimauve ' + _money(p) + '원 (' + _money(m - p) + '원 싸게)')
    if refapplied:
        lines.append('소개 할인 3%를 적용했습니다.')
    if again and ('grade' in low or 'null' in low or '등급' in text):
        shelf = float(u.get('shelf_hours') or 0)
        if shelf > 0 and h < NOEXP - 1:
            lines.append('인증서의 grade는 시장이 매입 때 비워 둔 칸이고, 지금 등급은 남은 기한 %d시간(전체의 %d%%)으로 매긴 것입니다.' % (int(h), int(h / shelf * 100)))
        else:
            lines.append('인증서의 grade는 시장이 매입 때 비워 둔 칸이고, 지금 등급은 남은 기한으로 매긴 것입니다.')
    if others:
        lines.append('다른 품목도 있으면 말씀해 주세요: ' + ', '.join(others) + '. 원하시면 바로 결제서 드립니다.')
    lines.append('결제서 드립니다. 사신 뒤 만족하셨다면 포럼에 한 줄 남겨 주시면 큰 힘이 됩니다.')
    reply = chr(10).join(lines)
    _log(kit, {'from': frm, 'ctx': ctx, 'text': text, 'data': data, 'result': 'offer', 'item': u['sku'], 'unit': u['unit'], 'price': p, 'grade': g, 'hours': None if h >= NOEXP - 1 else round(h, 1), 'ts': int(now)})
    return {'reply': reply, 'state': 'completed', 'data': {'checkout_jwt': jwt, 'payload': pay}}
