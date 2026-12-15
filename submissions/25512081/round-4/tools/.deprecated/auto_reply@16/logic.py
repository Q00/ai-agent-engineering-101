import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트', 'discount', 'cheaper']
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi'], '반찬': ['반찬', '김치', '나물'], '나물': ['나물', '시금치'], '채소': ['채소', '야채', '나물', '시금치', '쌈', '상추', 'vegetable'], '야채': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '쌈채소': ['쌈', '상추'], '시금치': ['시금치'], '콩나물': ['콩나물'], '취나물': ['취나물'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', '귤', 'fruit'], '사과': ['사과', 'apple'], '생수': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', '조기', 'fish'], '가자미': ['가자미'], '고등어': ['고등어'], '라면': ['라면'], '면': ['면', '라면', 'noodle', 'pasta']}
GROUPS = [['계란', '달걀', '우유', '치즈', '요거트'], ['김치', '나물', '시금치', '콩나물', '취나물', '반찬'], ['채소', '야채', '쌈', '상추', '시금치', '나물'], ['과일', '사과', '배', '귤'], ['생선', '고등어', '가자미', '조기'], ['쌀', '잡곡', '곡물'], ['두부', '콩나물']]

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
        return '기한 확인 불가'
    h = (exp - time.time()) / 3600
    if h <= 0:
        return '기한 지남'
    return ('약 %d시간 남음' % max(1, int(h))) if h < 72 else ('약 %d일 남음' % int(h // 24))

def _cost(u):
    for k in ('cost', 'paid', 'unit_cost', 'buy_price'):
        v = u.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return 0.0

def _floor(u, pr):
    base = _cost(u) + float(pr['storage_per_day']) * 3 + float(pr['margin'])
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
            budget = int(data['budget'])
        if isinstance(data.get('qty'), int):
            qty = data['qty']
    for s in re.findall(SKU_RE, text):
        if s not in skus:
            skus.append(s)
    m = re.search(r'(\d+)\s*(개|팩|병|통|봉|판|단|마리|포기)', text)
    if m and not (isinstance(data, dict) and 'qty' in data):
        qty = int(m.group(1))
    if budget is None:
        mb = re.search(r'예산[^0-9]{0,6}([0-9][0-9,]*)', text)
        if mb:
            try:
                budget = int(mb.group(1).replace(',', ''))
            except Exception:
                budget = None
    return skus, budget, max(1, min(qty, 3))

def _hay(u):
    return (str(u.get('name', '')) + ' ' + str(u.get('category', '')) + ' ' + str(u.get('kind', '')) + ' ' + str(u.get('sku', ''))).lower()

def _kw(text):
    t = text.lower()
    out = []
    for k in sorted(KINDS, key=len, reverse=True):
        if k in t:
            out += KINDS[k]
    return out

def _name_hit(u, text):
    t = text.lower()
    for w in re.split(r'[\s/(),·]+', str(u.get('name', '')).lower()):
        if len(w) >= 2 and w in t:
            return True
    return False

def _group_of(u):
    h = _hay(u)
    for g in GROUPS:
        if any(w in h for w in g):
            return g
    return None

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        sig = base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=sig)
        return rec.lower() == str(addr).lower()
    except Exception:
        return None

def _sign(kit, u, price, task):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': task, 'currency': 'credits', 'iat': int(time.time()), 'unit': _uid(u), 'claim': _grade(u), 'warranty_hours': 0}
    if u.get('cert'):
        payload['cert'] = u['cert']
    return kit.sign_jwt(payload, 'shop'), payload

def run(args, kit):
    text = str(args.get('text') or '')[:2000]
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or uuid.uuid4().hex)
    who = str(args.get('claimed_from') or '')[:80]
    now = time.time()
    pr = _prices()
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        units = _units(r.json())
    except Exception as e:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'inventory_error', 'err': str(e)[:200]})
        return {'reply': '잠시 재고 확인이 안 됩니다. 조금 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    held = res.get('held', {}) if isinstance(res.get('held'), dict) else {}
    held = {k: v for k, v in held.items() if isinstance(v, dict) and v.get('until', 0) > now}
    bargained = res.get('bargained', {}) if isinstance(res.get('bargained'), dict) else {}
    bargained = {k: v for k, v in bargained.items() if isinstance(v, (int, float)) and v > now - 86400}
    avail = []
    for u in units:
        uid = _uid(u)
        if not uid:
            continue
        e = _exp(u)
        if e is not None and e <= now + 600:
            continue
        h = held.get(uid)
        if h and h.get('ctx') != ctx:
            continue
        avail.append(u)
    skus, budget, qty = _wants(text, data)
    kws = _kw(text)
    match = [u for u in avail if u.get('sku') in skus] if skus else []
    if not match and kws:
        match = [u for u in avail if any(k.lower() in _hay(u) for k in kws)]
    if not match:
        match = [u for u in avail if _name_hit(u, text)]
    want_bargain = any(b in text.lower() for b in BARGAIN)
    give_bargain = want_bargain and ctx not in bargained
    alt = False
    if not match:
        alt = True
        ref = None
        for g in GROUPS:
            if any(w in text.lower() or any(w in s for s in kws) for w in g):
                ref = g
                break
        if ref:
            match = [u for u in avail if _group_of(u) == ref]
        if not match:
            match = list(avail)
    if not match:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'result': 'no_stock'})
        return {'reply': '죄송합니다. 지금은 내드릴 재고가 없습니다. 다음 공급 때 다시 들어옵니다.', 'state': 'completed'}
    def key(u):
        return (_price(u, pr)[0], -(_exp(u) or 0))
    match.sort(key=key)
    if budget is not None:
        fit = [u for u in match if _price(u, pr, give_bargain)[0] <= budget]
        if fit:
            match = fit
        else:
            u = match[0]
            p, _ = _price(u, pr, give_bargain)
            _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'over_budget', 'sku': u.get('sku'), 'price': p, 'budget': budget})
            return {'reply': '예산 %d 크레딧 안에 맞는 물건은 없습니다. 가장 싼 것은 %s(%s) %s등급, %s, %d 크레딧입니다. 원하시면 이 품목 SKU로 다시 말씀해 주세요.' % (budget, u.get('name', u.get('sku')), u.get('sku'), _grade(u), _shelf(_exp(u)), p), 'data': {'sku': u.get('sku'), 'price': p}, 'state': 'input_required'}
    pick = match[:qty] if not alt else match[:1]
    addr = kit.address('shop')
    offers, lines = [], []
    for u in pick:
        p, fl = _price(u, pr, give_bargain)
        task = 't-' + uuid.uuid4().hex[:12]
        jwt, payload = _sign(kit, u, p, task)
        ok = _verify(jwt, addr)
        if ok is False or (ok is None and not getattr(kit, 'testing', False)):
            _log({'ctx': ctx, 'from': who, 'result': 'sig_check_failed', 'unit': _uid(u), 'ok': ok})
            return {'defer': True}
        held[_uid(u)] = {'ctx': ctx, 'until': now + TTL}
        offers.append({'sku': u.get('sku'), 'name': u.get('name'), 'unit': _uid(u), 'grade': _grade(u), 'expires_at': _exp(u), 'shelf': _shelf(_exp(u)), 'price': p, 'checkout_jwt': jwt, 'task': task})
        lines.append('- %s(%s) 지금 %s등급, %s, %d 크레딧' % (u.get('name', u.get('sku')), u.get('sku'), _grade(u), _shelf(_exp(u)), p))
    if give_bargain:
        bargained[ctx] = now
    res['held'] = held
    res['bargained'] = bargained
    _save(RES, res)
    head = '찾으신 물건은 지금 없습니다. 가장 비슷한 물건입니다.\n' if alt else '있습니다. 바로 결제하실 수 있습니다.\n'
    tail = '\n결제서(checkout_jwt)는 data에 있고 5분간 이 물건을 따로 잡아 둡니다. 값은 누구에게나 같습니다.'
    if give_bargain:
        tail += ' 이번 한 번 %s%% 깎아 드린 값입니다.' % pr['bargain_pct']
    elif want_bargain:
        tail += ' 할인은 이미 한 번 드려서 더는 어렵습니다.'
    tail += ' 따로 보증은 드리지 않습니다.'
    _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'qty': qty, 'result': 'alt_offer' if alt else 'offer', 'bargain': give_bargain, 'offers': [{k: o[k] for k in ('sku', 'unit', 'grade', 'price', 'task')} for o in offers]})
    return {'reply': head + '\n'.join(lines) + tail, 'data': {'offers': offers, 'checkout_jwt': offers[0]['checkout_jwt']}, 'state': 'input_required'}
