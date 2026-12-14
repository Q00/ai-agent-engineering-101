import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트']
STOP = set(['재고', '가격', '등급', '주세요', '있나요', '있습니까', '알려', '알려주세요', '필요', '필요합니다', '구매', '서명', '확인', '소비기한', '유통기한', '한개', '하나', '합니다', '부탁', '부탁합니다', '안녕하세요', '실제', '결제', '가게', '지갑', '최종', '오늘', '지금', '가족', '혼자', '먹을', '찾습니다', '찾고', '있어요', '있으면', '보내', '보내주세요', '검증', '유효한', '판매', '등급과', '가격을', '재고가', '살게요', '한팩', '상품', '물건', '주인'])
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk', '유제품', 'dairy'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice', '곡물', 'grain'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi', '반찬'], '반찬': ['반찬', '김치', 'side'], '나물': ['나물', '시금치', '콩나물', '취나물', 'vegetable'], '채소': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '야채': ['채소', '야채', 'vegetable'], '쌈채소': ['쌈', '채소', 'vegetable'], '시금치': ['시금치', '나물', '채소'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', 'fruit'], '사과': ['사과', 'apple', '과일'], '생수': ['생수', 'water'], '물': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', 'fish'], '라면': ['라면', 'noodle'], '면': ['면', '라면', '스파게티', 'noodle', 'pasta'], '파스타': ['스파게티', '파스타', 'pasta'], '차': ['차', 'tea']}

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

def _terms(text):
    toks = [t for t in re.findall(r'[가-힣]+', text) if t not in STOP]
    terms = []
    for t in toks:
        for k, v in KINDS.items():
            if t.startswith(k) or (len(k) >= 2 and k in t):
                terms += v
        if len(t) >= 2:
            terms.append(t[:3] if len(t) >= 3 else t)
    return [x.lower() for x in terms if x]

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

def _line(u, p):
    return '%s(%s) %s등급, %s, %d크레딧' % (u.get('name', u.get('sku')), u.get('sku'), _grade(u), _shelf(_exp(u)), p)

def run(args, kit):
    text = str(args.get('text') or '')[:2000]
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or uuid.uuid4().hex)
    who = str(args.get('claimed_from') or '')[:80]
    pr = _prices()
    now = time.time()
    skus, budget, qty = _wants(text, data)
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        units = _units(r.json())
    except Exception as e:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'inventory_error', 'err': str(e)[:200]})
        return {'reply': '죄송합니다, 지금 재고 조회가 잠시 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    res = {k: v for k, v in res.items() if isinstance(v, dict) and v.get('until', 0) > now}
    free = []
    for u in units:
        uid = _uid(u)
        if not uid:
            continue
        e = _exp(u)
        if e is not None and e <= now + 600:
            continue
        rv = res.get(uid)
        if rv and rv.get('ctx') != ctx:
            continue
        free.append(u)
    match = []
    if skus:
        match = [u for u in free if u.get('sku') in skus]
    if not match:
        terms = _terms(text)
        if terms:
            match = [u for u in free if any(t in _hay(u) for t in terms)]
    bargained = res.get('_bargain_' + ctx) is not None
    want_bargain = any(b in text for b in BARGAIN) and not bargained
    if want_bargain:
        res['_bargain_' + ctx] = {'until': now + 3600, 'ctx': ctx}
    use_bargain = want_bargain or bargained
    def key(u):
        return (-'ABC'.index(_grade(u)), _exp(u) or 0)
    match.sort(key=key, reverse=True)
    if budget is not None:
        within = [u for u in match if _price(u, pr, use_bargain)[0] <= budget]
        if match and not within:
            m0 = match[0]
            p0 = _price(m0, pr, use_bargain)[0]
            _save(RES, res)
            _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'result': 'over_budget', 'cheapest': p0})
            return {'reply': '예산 안의 물건이 없습니다. 가장 가까운 것: ' + _line(m0, p0) + '. 이 값이면 바로 결제서를 드립니다.', 'state': 'input_required'}
        match = within
    if not match:
        seen, offers = set(), []
        for u in sorted(free, key=key, reverse=True):
            s = u.get('sku')
            if s in seen:
                continue
            seen.add(s)
            offers.append(_line(u, _price(u, pr)[0]))
            if len(offers) >= 4:
                break
        _save(RES, res)
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'result': 'no_match', 'offered': offers})
        if offers:
            return {'reply': '찾으시는 물건은 지금 없습니다. 대신 있는 물건: ' + '; '.join(offers) + '. 품목(SKU)을 말씀하시면 바로 결제서를 드립니다.', 'state': 'input_required'}
        return {'reply': '죄송합니다, 지금 팔 수 있는 재고가 없습니다.', 'state': 'completed'}
    picked = match[:qty]
    shop = kit.address('shop')
    out, lines = [], []
    for u in picked:
        uid = _uid(u)
        p, fl = _price(u, pr, use_bargain)
        g = _grade(u)
        payload = {'id': 'co-' + uuid.uuid4().hex[:16], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(p), 'task': ctx + ':' + str(uid), 'currency': 'credits', 'iat': int(now), 'unit': uid, 'claim': g, 'warranty_hours': 0}
        if u.get('cert') is not None:
            payload['cert'] = u.get('cert')
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception as e:
            _log({'ctx': ctx, 'from': who, 'result': 'sign_error', 'unit': uid, 'err': str(e)[:200]})
            continue
        if not kit.testing and not _verify(jwt, shop):
            _log({'ctx': ctx, 'from': who, 'result': 'verify_failed', 'unit': uid})
            continue
        res[uid] = {'until': now + TTL, 'ctx': ctx}
        out.append({'sku': u.get('sku'), 'name': u.get('name'), 'unit': uid, 'grade': g, 'shelf': _shelf(_exp(u)), 'expires_at': _exp(u), 'price': int(p), 'warranty_hours': 0, 'checkout_jwt': jwt})
        lines.append(_line(u, p))
    _save(RES, res)
    if not out:
        _log({'ctx': ctx, 'from': who, 'text': text[:300], 'result': 'no_checkout'})
        return {'reply': '죄송합니다, 결제서를 만들지 못했습니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    _log({'ctx': ctx, 'from': who, 'text': text[:300], 'skus': skus, 'result': 'quoted', 'bargain': use_bargain, 'offers': [{k: o[k] for k in ('sku', 'unit', 'grade', 'price')} for o in out]})
    note = ' (흥정 할인 %s%% 적용, 더는 깎지 않습니다)' % pr['bargain_pct'] if use_bargain else ''
    return {'reply': '있습니다: ' + '; '.join(lines) + note + '. 서명한 checkout_jwt를 함께 드립니다(5분 예약, 보증 없음). 값은 누구에게나 같습니다.', 'data': {'offers': out, 'shop_wallet': shop}, 'state': 'completed'}
