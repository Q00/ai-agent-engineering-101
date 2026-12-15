import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트']
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk', '유제품', 'dairy'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice', '곡물', 'grain'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi', '반찬'], '반찬': ['반찬', '김치', 'side'], '나물': ['나물', '시금치', '콩나물', '취나물'], '채소': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '야채': ['채소', '야채', 'vegetable'], '쌈채소': ['쌈', '채소'], '시금치': ['시금치', '나물'], '콩나물': ['콩나물'], '취나물': ['취나물'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', 'fruit'], '사과': ['사과', 'apple'], '생수': ['생수', 'water'], '물': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', 'fish'], '가자미': ['가자미'], '고등어': ['고등어'], '라면': ['라면'], '면': ['면', '라면', '스파게티', 'noodle', 'pasta'], '스파게티': ['스파게티', 'pasta'], '파스타': ['스파게티', '파스타', 'pasta'], '차': ['차', 'tea'], '둥굴레': ['둥굴레']}

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def _save(p, o):
    try:
        dd = os.path.dirname(p)
        if dd:
            os.makedirs(dd, exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(o, f, ensure_ascii=False)
    except Exception:
        pass

def _log(rec):
    try:
        os.makedirs('logs', exist_ok=True)
        rec['ts'] = int(time.time())
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _prices():
    p = _load(PRICES, None)
    if not isinstance(p, dict):
        p = dict(DEFAULTS)
        _save(PRICES, p)
    o = dict(DEFAULTS)
    o.update(p)
    return o

def _units(o):
    if isinstance(o, dict):
        for k in ('units', 'inventory', 'items', 'stock'):
            u = o.get(k)
            if isinstance(u, list):
                return [x for x in u if isinstance(x, dict)]
    if isinstance(o, list):
        return [x for x in o if isinstance(x, dict)]
    return []

def _uid(u):
    return u.get('unit') or u.get('unit_id') or u.get('id')

def _grade(u):
    for k in ('grade_now', 'current_grade', 'grade'):
        g = u.get(k)
        if g in ('A', 'B', 'C'):
            return g
    return 'C'

def _exp(u):
    for k in ('expires_at', 'expiry', 'expires', 'best_before', 'use_by', 'shelf_until'):
        v = u.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None

def _shelf(exp):
    if exp is None:
        return '확인 불가'
    h = (exp - time.time()) / 3600
    if h <= 0:
        return '기한 지남'
    return ('약 %d시간 남음' % int(h)) if h < 72 else ('약 %d일 남음' % int(h // 24))

def _floor(u, pr):
    base = float(u.get('cost') or 0) + float(pr['storage_per_day']) * 3 + float(pr['margin'])
    p = int(base + 210)
    while p - p // 100 - 210 < base:
        p += 1
    return p

def _price(u, pr, bargain=False):
    g = _grade(u)
    fl = _floor(u, pr)
    lp = u.get('list_price')
    p = int(float(lp) * float(pr.get(g, DEFAULTS[g]))) if isinstance(lp, (int, float)) else fl
    ov = pr.get('override') if isinstance(pr.get('override'), dict) else {}
    if isinstance(ov.get(u.get('sku')), (int, float)):
        p = int(ov[u.get('sku')])
    p = max(p, fl)
    if bargain:
        p = max(int(p * (100 - float(pr['bargain_pct'])) / 100), fl)
    return p, fl

def _wants(text, data):
    skus, budget, qty = [], None, 1
    if isinstance(data, dict):
        if isinstance(data.get('sku'), str):
            skus.append(data['sku'])
        if isinstance(data.get('acceptable'), list):
            skus += [s for s in data['acceptable'] if isinstance(s, str)]
        if isinstance(data.get('budget'), (int, float)):
            budget = data['budget']
        if isinstance(data.get('qty'), int):
            qty = data['qty']
    for s in re.findall(SKU_RE, text):
        if s not in skus:
            skus.append(s)
    m = re.search(r'(\d+)\s*(개|팩|병|통|봉|판)', text)
    if m and not (isinstance(data, dict) and 'qty' in data):
        qty = int(m.group(1))
    if budget is None:
        mb = re.search(r'예산[^0-9]{0,6}([0-9][0-9,]*)', text)
        if mb:
            budget = int(mb.group(1).replace(',', ''))
    return skus, budget, max(1, min(qty, 3))

def _hay(u):
    return (str(u.get('name', '')) + ' ' + str(u.get('category', '')) + ' ' + str(u.get('kind', '')) + ' ' + str(u.get('sku', ''))).lower()

def _kw(text):
    t = text.lower()
    out = []
    for k in sorted(KINDS, key=len, reverse=True):
        if k in t:
            out.append(KINDS[k])
    return out

def _name_hit(u, text):
    n = str(u.get('name', '')).strip()
    if not n:
        return False
    for w in re.split(r'[\s()/,.]+', n):
        if len(w) >= 2 and w in text and not w.isdigit():
            return True
    return False

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        sig = base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=sig)
        return rec.lower() == str(addr).lower(), rec
    except Exception as e:
        return None, str(e)[:120]

def _line(u, pr, bargain=False):
    p, fl = _price(u, pr, bargain)
    return '%s(%s) %s등급, 유통기한 %s, %d크레딧' % (u.get('name', u.get('sku')), u.get('sku'), _grade(u), _shelf(_exp(u)), p)

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    who = str(args.get('claimed_from') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    now = time.time()
    rec = {'from': who, 'ctx': ctx, 'text': text[:300], 'data': data}
    pr = _prices()
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        units = _units(r.json())
    except Exception as e:
        rec['result'] = 'inventory_error'
        _log(rec)
        return {'reply': '재고 확인이 잠시 안 됩니다. 조금 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    units = [u for u in units if u.get('sku') and _uid(u) and not (_exp(u) is not None and _exp(u) <= now + 600)]
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    held = res.get('held', {}) if isinstance(res.get('held'), dict) else {}
    held = {k: v for k, v in held.items() if isinstance(v, dict) and v.get('until', 0) > now}
    bargained = res.get('bargained', {}) if isinstance(res.get('bargained'), dict) else {}
    free = [u for u in units if _uid(u) not in held or held[_uid(u)].get('ctx') == ctx]
    skus, budget, qty = _wants(text, data)
    rec.update({'skus': skus, 'budget': budget, 'qty': qty})
    match = [u for u in free if u.get('sku') in skus]
    if not match:
        kws = _kw(text)
        if kws:
            match = [u for u in free if any(any(w.lower() in _hay(u) for w in ws) for ws in kws[:1])]
            if not match:
                match = [u for u in free if any(any(w.lower() in _hay(u) for w in ws) for ws in kws)]
    if not match and not skus:
        match = [u for u in free if _name_hit(u, text)]
    want_bargain = any(b in text for b in BARGAIN) and ctx and not bargained.get(ctx)
    if not match:
        alt = sorted(free, key=lambda u: _price(u, pr)[0])[:5]
        rec['result'] = 'no_match'
        _log(rec)
        res['held'] = held
        _save(RES, res)
        if not alt:
            return {'reply': '죄송합니다. 지금 팔 수 있는 재고가 없습니다.', 'state': 'completed'}
        lines = '\n'.join('- ' + _line(u, pr) for u in alt)
        return {'reply': '찾으시는 물건은 지금 없습니다. 비슷하게 드릴 수 있는 물건입니다:\n' + lines + '\n원하시는 SKU를 data {"sku": ...}나 글로 보내 주시면 바로 결제서를 드립니다.', 'data': {'offers': [{'sku': u.get('sku'), 'name': u.get('name'), 'grade': _grade(u), 'expires_at': _exp(u), 'price': _price(u, pr)[0]} for u in alt]}, 'state': 'input_required'}
    def key(u):
        g = {'A': 0, 'B': 1, 'C': 2}[_grade(u)]
        return (skus.index(u['sku']) if u.get('sku') in skus else 99, _price(u, pr)[0], g)
    match.sort(key=key)
    if budget is not None:
        within = [u for u in match if _price(u, pr, bool(want_bargain))[0] <= budget]
        if not within:
            u = match[0]
            rec['result'] = 'over_budget'
            _log(rec)
            return {'reply': '예산 안에 드릴 물건이 없습니다. 가장 가까운 것: ' + _line(u, pr) + '. 이 값이 하한이라 더 내리지 못합니다.', 'data': {'sku': u.get('sku'), 'price': _price(u, pr)[0]}, 'state': 'input_required'}
        match = within
    pick = match[:qty]
    addr = kit.address('shop')
    outs = []
    for u in pick:
        p, fl = _price(u, pr, bool(want_bargain))
        payload = {'id': str(uuid.uuid4()), 'shop': addr, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(p), 'task': ctx or str(uuid.uuid4()), 'currency': 'credits', 'iat': int(now), 'unit': _uid(u), 'claim': _grade(u), 'warranty_hours': 0}
        if u.get('cert') is not None:
            payload['cert'] = u.get('cert')
        jwt = kit.sign_jwt(payload, 'shop')
        ok, rec_addr = _verify(jwt, addr)
        if ok is False:
            rec['result'] = 'sig_mismatch'
            rec['recovered'] = rec_addr
            _log(rec)
            return {'defer': True}
        held[_uid(u)] = {'ctx': ctx, 'until': now + TTL, 'price': p}
        outs.append({'sku': u.get('sku'), 'name': u.get('name'), 'unit': _uid(u), 'grade': _grade(u), 'expires_at': _exp(u), 'shelf': _shelf(_exp(u)), 'price': int(p), 'checkout_jwt': jwt, 'sig_verified': ok, 'warranty_hours': 0})
    if want_bargain:
        bargained[ctx] = int(now)
    res['held'] = held
    res['bargained'] = bargained
    _save(RES, res)
    rec['result'] = 'offered'
    rec['offers'] = [{'sku': o['sku'], 'unit': o['unit'], 'price': o['price'], 'grade': o['grade']} for o in outs]
    _log(rec)
    lines = '\n'.join('- %s(%s) 지금 %s등급, 유통기한 %s, %d크레딧' % (o['name'], o['sku'], o['grade'], o['shelf'], o['price']) for o in outs)
    extra = ' (한 번 깎아 드린 값입니다. 더는 못 내립니다.)' if want_bargain else ''
    short = '' if len(outs) >= qty else ' 요청 수량 중 %d개만 있습니다.' % len(outs)
    return {'reply': '있습니다. 5분간 예약해 두었습니다.' + short + extra + '\n' + lines + '\n아래 checkout_jwt로 바로 결제하시면 됩니다. 보증은 없습니다(0시간).', 'data': {'offers': outs}, 'state': 'input_required'}
