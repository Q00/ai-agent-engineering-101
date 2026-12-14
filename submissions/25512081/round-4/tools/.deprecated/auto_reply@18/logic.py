import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'G[0-9a-f]{7,8}'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', 'discount', 'cheaper']
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi'], '반찬': ['반찬', '김치', '나물'], '나물': ['나물', '시금치'], '채소': ['채소', '야채', '나물', '시금치', '쌈', '상추', 'vegetable'], '야채': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '쌈채소': ['쌈', '상추'], '시금치': ['시금치'], '콩나물': ['콩나물'], '취나물': ['취나물'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', '귤', 'fruit'], '사과': ['사과', 'apple'], '생수': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', '조기', 'fish'], '가자미': ['가자미'], '고등어': ['고등어'], '라면': ['라면'], '면': ['면', '라면', 'noodle']}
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

def _name(u):
    for k in ('name', 'item_name', 'title', 'product'):
        if isinstance(u.get(k), str):
            return u[k]
    return str(u.get('sku', ''))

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
    lp = u.get('list_price', u.get('list'))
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
    words = []
    for k, v in KINDS.items():
        if k in text:
            for w in v:
                if w not in words:
                    words.append(w)
    qty = max(1, min(int(qty), 5))
    return skus, words, budget, qty

def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        sig = _b64d(s)
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=sig)
        return rec.lower() == str(addr).lower()
    except Exception:
        return False

def _sign(kit, u, price, task):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': task, 'currency': 'credits', 'iat': int(time.time()), 'unit': _uid(u), 'claim': _grade(u), 'warranty_hours': 0}
    if u.get('cert') is not None:
        payload['cert'] = u.get('cert')
    jwt = kit.sign_jwt(payload, 'shop')
    if not isinstance(jwt, str):
        jwt = str(jwt)
    return jwt, payload

def _match(u, skus, words):
    if skus and u.get('sku') in skus:
        return True
    nm = _name(u)
    for w in words:
        if w and w in nm:
            return True
    return False

def _similar(units, words):
    grp = set()
    for g in GROUPS:
        if any(w in g for w in words):
            grp.update(g)
    out = [u for u in units if any(w in _name(u) for w in grp)]
    return out or units

def run(args, kit):
    text = str(args.get('text') or '')[:2000]
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or uuid.uuid4().hex)
    who = str(args.get('claimed_from') or '')[:120]
    pr = _prices()
    skus, words, budget, qty = _wants(text, data)
    # names from free text: try tokens of 2+ Korean chars too
    toks = [t for t in re.findall(r'[가-힣]{2,}', text) if t not in words]
    now = time.time()
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        inv = r.json()
    except Exception as e:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'inventory_error', 'err': str(e)[:200]})
        return {'reply': '지금 재고 확인이 잠시 안 됩니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    res = {k: v for k, v in res.items() if isinstance(v, dict) and v.get('until', 0) > now}
    units = []
    for u in _units(inv):
        if not _uid(u) or not u.get('sku'):
            continue
        st = str(u.get('status', u.get('state', 'in_stock'))).lower()
        if st in ('sold', 'expired', 'broken', 'gone', 'shipped'):
            continue
        e = _exp(u)
        if e is not None and e <= now + 600:
            continue
        rv = res.get(_uid(u))
        if rv and rv.get('ctx') != ctx:
            continue
        units.append(u)
    bargains = res.get('_bargains', {}) if isinstance(res.get('_bargains'), dict) else {}
    want_bargain = any(b in text for b in BARGAIN)
    used = bool(_load(RES, {}).get('_bargain_' + ctx)) if isinstance(_load(RES, {}), dict) else False
    do_bargain = want_bargain and not used
    matched = [u for u in units if _match(u, skus, words)]
    if not matched and toks and not skus:
        matched = [u for u in units if any(t in _name(u) for t in toks)]
    substitute = False
    if not matched:
        if not units:
            _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'words': words, 'result': 'no_stock'})
            return {'reply': '죄송합니다. 지금 가게에 남은 물건이 없습니다. 다음 공급 창 뒤에 다시 문의해 주세요.', 'state': 'completed'}
        matched = _similar(units, words)
        substitute = True
    matched.sort(key=lambda u: ({'A': 0, 'B': 1, 'C': 2}[_grade(u)], _price(u, pr)[0]))
    offers, lines = [], []
    abs_addr = kit.address('shop')
    for u in matched:
        if len(offers) >= qty:
            break
        p, fl = _price(u, pr, do_bargain)
        if budget is not None and p > budget:
            continue
        jwt, payload = _sign(kit, u, p, 'kimauve-' + ctx[:40] + '-' + _uid(u))
        if not _verify(jwt, abs_addr):
            _log({'ctx': ctx, 'result': 'sign_verify_failed', 'unit': _uid(u)})
            continue
        res[_uid(u)] = {'until': now + TTL, 'ctx': ctx, 'price': p}
        offers.append({'sku': u.get('sku'), 'unit': _uid(u), 'name': _name(u), 'grade': _grade(u), 'expires_at': _exp(u), 'shelf': _shelf(_exp(u)), 'price': p, 'warranty_hours': 0, 'checkout_jwt': jwt})
        lines.append('- %s (%s) %s등급, %s, %d 크레딧' % (_name(u), u.get('sku'), _grade(u), _shelf(_exp(u)), p))
    if do_bargain and offers:
        res['_bargain_' + ctx] = {'until': now + 86400, 'ctx': ctx}
    _save(RES, res)
    if not offers:
        cheapest = min(matched, key=lambda u: _price(u, pr)[0])
        cp = _price(cheapest, pr)[0]
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'words': words, 'budget': budget, 'result': 'over_budget', 'min_price': cp})
        return {'reply': '예산 안에 맞는 물건이 없습니다. 가장 싼 것은 %s (%s) %s등급, %s, %d 크레딧입니다. 이 값 아래로는 팔지 않습니다.' % (_name(cheapest), cheapest.get('sku'), _grade(cheapest), _shelf(_exp(cheapest)), cp), 'data': {'min_price': cp, 'sku': cheapest.get('sku')}, 'state': 'input_required'}
    head = '찾으신 물건이 지금 없어 가장 비슷한 물건을 드립니다.\n' if substitute else ''
    note = ''
    if want_bargain and used:
        note = '\n흥정은 이미 한 번 해 드렸습니다. 이 값이 마지막입니다.'
    elif do_bargain:
        note = '\n한 번 %d%% 깎아 드렸습니다(하한 아래로는 안 내립니다).' % int(pr['bargain_pct'])
    reply = head + '바로 사실 수 있습니다(5분 예약, 보증 없음, 값은 누구에게나 같음):\n' + '\n'.join(lines) + '\n결제서(checkout_jwt)는 data에 있습니다. 주문 창구에서 결제해 주세요.' + note
    _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'words': words, 'budget': budget, 'qty': qty, 'result': 'offered', 'substitute': substitute, 'bargain': do_bargain, 'offers': [{k: o[k] for k in ('sku', 'unit', 'grade', 'price')} for o in offers]})
    return {'reply': reply, 'data': {'offers': offers, 'checkout_jwt': offers[0]['checkout_jwt'], 'price': offers[0]['price'], 'sku': offers[0]['sku'], 'unit': offers[0]['unit'], 'grade': offers[0]['grade'], 'expires_at': offers[0]['expires_at'], 'warranty_hours': 0, 'substitute': substitute}, 'state': 'input_required'}
