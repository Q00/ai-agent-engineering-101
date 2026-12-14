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
    return skus, words, budget, max(1, min(qty, 3))

def _hay(u):
    return (str(u.get('name', '')) + ' ' + str(u.get('sku', '')) + ' ' + str(u.get('kind', '')) + ' ' + str(u.get('category', ''))).lower()

def _name_hit(u, text):
    n = str(u.get('name', ''))
    toks = [t for t in re.split(r'[\s/()\[\],]+', n) if len(t) >= 2]
    return any(t in text for t in toks)

def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=_b64d(s))
        return rec.lower() == str(addr).lower()
    except Exception:
        return False

def _sign(kit, u, price):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': 't-' + uuid.uuid4().hex[:16], 'currency': 'credits', 'iat': int(time.time()), 'unit': _uid(u), 'claim': _grade(u), 'warranty_hours': 0}
    cert = u.get('cert') or u.get('certificate')
    if cert:
        payload['cert'] = cert
    jwt = kit.sign_jwt(payload, 'shop')
    if not isinstance(jwt, str):
        return None, payload
    if not kit.testing and not _verify(jwt, kit.address('shop')):
        return None, payload
    return jwt, payload

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    who = str(args.get('claimed_from') or '')
    skus, words, budget, qty = _wants(text, data)
    tl = text.lower()
    pr = _prices()
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        inv = _units(r.json())
    except Exception as e:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'inventory_error', 'err': str(e)[:200]})
        return {'reply': '재고 확인이 잠시 안 됩니다. 1~2분 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    now = time.time()
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    bg = res.get('_bargained') if isinstance(res.get('_bargained'), dict) else {}
    resv = {k: v for k, v in res.items() if not k.startswith('_') and isinstance(v, dict) and v.get('until', 0) > now}
    avail = []
    for u in inv:
        e = _exp(u)
        if e is not None and e <= now + 600:
            continue
        uid = _uid(u)
        if not uid:
            continue
        rv = resv.get(uid)
        if rv and rv.get('ctx') != ctx:
            continue
        avail.append(u)
    want_bargain = any(b in tl for b in BARGAIN)
    bargain = want_bargain and ctx and not bg.get(ctx)
    match = [u for u in avail if u.get('sku') in skus]
    if not match and words:
        match = [u for u in avail if any(w.lower() in _hay(u) for w in words)]
    if not match and not skus and not words:
        match = [u for u in avail if _name_hit(u, text)]
    alt = False
    if not match:
        alt = True
        grp = set()
        for g in GROUPS:
            if any(w in g for w in words) or any(x in text for x in g):
                grp.update(g)
        if grp:
            match = [u for u in avail if any(w.lower() in _hay(u) for w in grp)]
        if not match:
            match = list(avail)
    order = {'A': 0, 'B': 1, 'C': 2}
    match.sort(key=lambda u: (order.get(_grade(u), 3), -(_exp(u) or 0)))
    if budget is not None:
        inb = [u for u in match if _price(u, pr, bargain)[0] <= budget]
        if inb:
            match = inb
    picked, seen = [], set()
    for u in match:
        if len(picked) >= qty:
            break
        picked.append(u)
    if not picked:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'words': words, 'result': 'no_stock'})
        return {'reply': '죄송합니다. 지금 내 드릴 수 있는 재고가 없습니다. 다음 입고 때 다시 찾아 주세요.', 'state': 'rejected'}
    lines, offers = [], []
    for u in picked:
        p, fl = _price(u, pr, bargain)
        jwt, payload = _sign(kit, u, p)
        if not jwt:
            continue
        res[_uid(u)] = {'until': now + TTL, 'ctx': ctx}
        offers.append({'sku': u.get('sku'), 'name': u.get('name'), 'unit': _uid(u), 'grade': _grade(u), 'expires_at': _exp(u), 'price': p, 'checkout_jwt': jwt, 'warranty_hours': 0})
        lines.append('- %s (%s) %s등급, %s, %d 크레딧' % (u.get('name', u.get('sku')), u.get('sku'), _grade(u), _shelf(_exp(u)), p))
    if not offers:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'sign_failed'})
        return {'reply': '결제서 서명 확인이 잠시 안 됩니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    if bargain:
        bg[ctx] = int(now)
    res['_bargained'] = {k: v for k, v in bg.items() if now - v < 86400}
    for k in list(res.keys()):
        if not k.startswith('_') and isinstance(res[k], dict) and res[k].get('until', 0) <= now:
            del res[k]
    _save(RES, res)
    head = '찾으시는 물건이 지금 없어 가장 비슷한 물건을 드립니다.' if alt else '있습니다. 지금 등급 그대로 드립니다.'
    if want_bargain:
        head += (' 한 번 %s%% 깎아 드렸습니다.' % pr['bargain_pct']) if bargain else ' 할인은 이미 한 번 드려서 이 값이 최종가입니다.'
    if len(offers) < qty:
        head += ' (요청 %d개 중 %d개만 있습니다)' % (qty, len(offers))
    reply = head + '\n' + '\n'.join(lines) + '\n결제서(checkout_jwt)는 data에 있고 5분간 예약해 둡니다. 보증은 없습니다(0시간).'
    _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'words': words, 'budget': budget, 'result': 'alt_offer' if alt else 'offer', 'bargain': bool(bargain), 'offers': [{k: o[k] for k in ('sku', 'unit', 'grade', 'price')} for o in offers]})
    return {'reply': reply, 'data': {'offers': offers, 'checkout_jwt': offers[0]['checkout_jwt'], 'price': offers[0]['price'], 'sku': offers[0]['sku'], 'currency': 'credits'}, 'state': 'input_required'}
