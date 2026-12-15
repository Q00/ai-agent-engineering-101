import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트']
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk', '유제품', 'dairy'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice', '곡물', 'grain'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi'], '반찬': ['반찬', '김치', 'side'], '나물': ['나물', '시금치', '콩나물', '취나물'], '채소': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '야채': ['채소', '야채', 'vegetable'], '쌈채소': ['쌈', '상추'], '시금치': ['시금치'], '콩나물': ['콩나물'], '취나물': ['취나물'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', 'fruit'], '사과': ['사과', 'apple'], '생수': ['생수', 'water'], '물': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', 'fish'], '가자미': ['가자미'], '고등어': ['고등어'], '라면': ['라면'], '면': ['면', '라면', '스파게티', 'noodle', 'pasta'], '스파게티': ['스파게티', 'pasta'], '파스타': ['스파게티', '파스타', 'pasta'], '차': ['차', 'tea'], '둥굴레': ['둥굴레']}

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
    n = str(u.get('name', '')).strip().lower()
    if not n:
        return False
    t = text.lower()
    if n in t:
        return True
    for w in re.split(r'[\s/(),·]+', n):
        if len(w) >= 2 and w in t:
            return True
    return False

def _match(u, skus, kws, text):
    if u.get('sku') in skus:
        return 3
    if _name_hit(u, text):
        return 2
    h = _hay(u)
    for group in kws:
        if any(w.lower() in h for w in group):
            return 1
    return 0

def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=_b64d(s))
        return str(rec).lower() == str(addr).lower()
    except Exception:
        return False

def _offer(u, price, task, kit):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': task, 'currency': 'credits', 'iat': int(time.time()), 'unit': _uid(u), 'claim': _grade(u), 'warranty_hours': 0}
    cert = u.get('cert') or u.get('certificate')
    if cert is not None:
        payload['cert'] = cert
    jwt = kit.sign_jwt(payload, 'shop')
    if getattr(kit, 'testing', False) and not _verify(jwt, kit.address('shop')):
        return payload, jwt, 'test'
    return payload, jwt, ('ok' if _verify(jwt, kit.address('shop')) else 'bad')

def run(args, kit):
    text = str(args.get('text') or '')[:2000]
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or uuid.uuid4().hex[:8])
    who = str(args.get('claimed_from') or '')[:80]
    rec = {'ctx': ctx, 'from_claimed': who, 'text': text[:300], 'data': data}
    pr = _prices()
    skus, budget, qty = _wants(text, data)
    kws = _kw(text)
    now = time.time()
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    res = {k: v for k, v in res.items() if isinstance(v, dict) and (v.get('exp', 0) > now or k.startswith('bargain:'))}
    want_bargain = any(b in text for b in BARGAIN)
    bkey = 'bargain:' + ctx
    bargain = False
    if want_bargain and bkey not in res:
        bargain = True
        res[bkey] = {'exp': now + 86400, 'used': True}
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        units = _units(r.json())
    except Exception as e:
        rec.update({'result': 'inventory_error', 'err': str(e)[:200]})
        _log(rec)
        return {'reply': '죄송합니다. 지금 재고를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'completed'}
    avail = []
    for u in units:
        uid = _uid(u)
        if not uid or not u.get('sku'):
            continue
        if u.get('status') in ('sold', 'reserved_sold', 'gone'):
            continue
        e = _exp(u)
        if e is not None and e <= now + 600:
            continue
        rv = res.get(uid)
        if rv and rv.get('ctx') != ctx:
            continue
        avail.append(u)
    hits = [(m, u) for u in avail for m in [_match(u, skus, kws, text)] if m > 0]
    alt = False
    if hits:
        hits.sort(key=lambda x: (-x[0], _price(x[1], pr)[0]))
        pool = [u for _, u in hits]
    else:
        alt = True
        pool = sorted(avail, key=lambda u: (-int(_grade(u) == 'A'), _price(u, pr)[0]))
    if budget is not None:
        inb = [u for u in pool if _price(u, pr, bargain)[0] <= budget]
        if inb:
            pool = inb
    if not pool:
        rec.update({'result': 'no_stock', 'skus': skus})
        _log(rec)
        return {'reply': '죄송합니다. 지금은 팔 수 있는 재고가 없습니다. 물건이 다시 들어오면 카드에 바로 올리겠습니다.', 'state': 'completed'}
    chosen, seen = [], set()
    for u in pool:
        if len(chosen) >= qty:
            break
        chosen.append(u)
    offers, lines = [], []
    for u in chosen:
        price, fl = _price(u, pr, bargain)
        if price - price // 100 - 210 <= 0:
            continue
        task = 'kimauve-' + ctx[:24] + '-' + uuid.uuid4().hex[:6]
        payload, jwt, st = _offer(u, price, task, kit)
        if st == 'bad':
            rec.setdefault('sig_fail', []).append(_uid(u))
            continue
        res[_uid(u)] = {'exp': now + TTL, 'ctx': ctx, 'price': price}
        offers.append({'sku': u.get('sku'), 'name': u.get('name'), 'unit': _uid(u), 'grade': _grade(u), 'shelf': _shelf(_exp(u)), 'expires_at': _exp(u), 'price': price, 'checkout_jwt': jwt, 'warranty_hours': 0})
        lines.append('- %s (%s) 등급 %s, 유통기한 %s, %d 크레딧' % (u.get('name') or u.get('sku'), u.get('sku'), _grade(u), _shelf(_exp(u)), price))
    _save(RES, res)
    if not offers:
        rec.update({'result': 'sign_fail'})
        _log(rec)
        return {'reply': '죄송합니다. 지금은 결제서를 발급할 수 없습니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'completed'}
    head = ('찾으시는 물건은 지금 없습니다. 가장 비슷한 물건을 드립니다:' if alt else '있습니다. 바로 사실 수 있습니다:')
    if bargain:
        head += ' (흥정 한 번, 3% 깎아 드렸습니다. 더는 깎을 수 없습니다.)'
    elif want_bargain:
        head += ' (흥정은 이미 한 번 해 드려서 이 값이 마지막입니다.)'
    tail = '\n결제서(checkout_jwt)는 data에 있고 5분 동안 이 물건을 잡아 둡니다. 등급은 지금 등급 그대로이고, 보증은 따로 약속하지 않습니다. 값은 누구에게나 같습니다.'
    rec.update({'result': 'offer_alt' if alt else 'offer', 'offers': [{k: o[k] for k in ('sku', 'unit', 'grade', 'price')} for o in offers], 'bargain': bargain})
    _log(rec)
    return {'reply': head + '\n' + '\n'.join(lines) + tail, 'data': {'shop': kit.name, 'offers': offers, 'alternative': alt}, 'state': 'input_required'}
