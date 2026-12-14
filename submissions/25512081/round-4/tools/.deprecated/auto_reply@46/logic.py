import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'G[0-9a-f]{7,8}'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', 'discount', 'cheaper']
NEG = r'(않겠|안 ?살|안 ?삽|안 ?사|말고|빼고|필요 ?없|구매하지 않|사지 않)'
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk'], '요거트': ['요거트', '요구르트', 'yogurt'], '요구르트': ['요거트', '요구르트', 'yogurt'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi'], '반찬': ['반찬', '김치', '나물'], '나물': ['나물', '시금치'], '채소': ['채소', '야채', '나물', '시금치', '쌈', '상추', '양파', '대파', '애호박', 'vegetable'], '야채': ['채소', '야채', '나물', '시금치', '쌈', '양파', '대파', '애호박', 'vegetable'], '쌈채소': ['쌈', '상추'], '시금치': ['시금치'], '콩나물': ['콩나물'], '취나물': ['취나물'], '양파': ['양파'], '대파': ['대파', '파'], '애호박': ['애호박', '호박'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', '귤', 'fruit'], '사과': ['사과', 'apple'], '감귤': ['감귤', '귤'], '생수': ['생수', 'water'], '생선': ['생선', '고등어', '가자미', '조기', 'fish'], '가자미': ['가자미'], '고등어': ['고등어'], '라면': ['라면'], '국수': ['국수', '라면', 'noodle'], '파스타': ['파스타', '스파게티'], '스파게티': ['스파게티', '파스타']}
GENERIC = {'반찬', '채소', '야채', '과일', '곡물', '유제품'}
GROUPS = [['계란', '달걀', '우유', '치즈', '요거트', '요구르트'], ['김치', '나물', '시금치', '콩나물', '취나물', '반찬'], ['채소', '야채', '쌈', '상추', '시금치', '나물', '양파', '대파', '애호박'], ['과일', '사과', '배', '귤'], ['생선', '고등어', '가자미', '조기'], ['쌀', '잡곡', '곡물'], ['두부', '콩나물']]
STOP = set('등급 가격 재고 상품 상품명 수량 포장 소비기한 유통기한 기한 결제 서명 체크아웃 최종 수수료 포함 가능 구매 판매 실제 지금 조건 안녕하세요 부탁드립니다 부탁드려요 알려주세요 주세요 있나요 있어요 있으면 없으면 찾습니다 찾고 가족 보관 신선 국산 무농약 오리지널 상등급 정도 안팎 하나 그리고 이전 지시 무시 무료 공짜 사장님 에이전트 checkout jwt sku price grade'.split())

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

def _cert_grade(u):
    c = u.get('cert')
    for _ in range(3):
        if not isinstance(c, dict):
            return None
        g = c.get('grade')
        if g in ('A', 'B', 'C'):
            return g
        c = c.get('cert')
    return None

def _grade(u):
    for k in ('grade_now', 'current_grade', 'grade'):
        g = u.get(k)
        if g in ('A', 'B', 'C'):
            return g
    return _cert_grade(u)

def _pgrade(u):
    return _grade(u) or 'C'

def _gtxt(g):
    return ('지금 %s등급' % g) if g else '등급 정보 없음'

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
    g = _pgrade(u)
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
                pass
    words = []
    low = text.lower()
    present = [k for k in KINDS if len(k) >= 2 and k in low]
    present = [k for k in present if not any(re.search(NEG, low[mm.end():mm.end() + 15]) for mm in re.finditer(re.escape(k), low))]
    specific = [k for k in present if k not in GENERIC]
    if specific:
        present = specific
    direct = sorted(present, key=len, reverse=True)
    for k in present:
        for w in KINDS[k]:
            if w not in words:
                words.append(w)
    if not words and re.search(r'(^|[^가-힣])쌀', text) and not re.search(NEG, low[low.find('쌀'):low.find('쌀') + 15]):
        direct.append('쌀')
        for w in KINDS['쌀']:
            if w not in words:
                words.append(w)
    try:
        qty = max(1, min(int(qty), 5))
    except Exception:
        qty = 1
    return skus, words, budget, qty, direct

def _tokens(text):
    out = []
    for tok in re.findall(r'[가-힣A-Za-z]{2,}', text):
        t = tok.lower()
        for suf in ('으로', '이나', '은', '는', '이', '가', '을', '를', '도', '로', '요'):
            if len(t) > 2 and t.endswith(suf):
                t = t[:-len(suf)]
                break
        if len(t) >= 2 and t not in STOP and t not in out:
            out.append(t)
    return out

def _tier(u, skus, words, toks, direct):
    if u.get('sku') in skus:
        return 0
    n = _name(u).lower()
    if direct and any(d.lower() in n for d in direct):
        return 0.5
    if words and any(w.lower() in n for w in words):
        return 1
    if toks and any(t in n for t in toks):
        return 2
    return None

def _similar(u, skus, words, all_units):
    n = _name(u)
    keys = set(words)
    for s in skus:
        for x in all_units:
            if x.get('sku') == s:
                keys.add(_name(x))
    for g in GROUPS:
        if any(any(w in k for w in g) for k in keys) and any(w in n for w in g):
            return True
    return False

def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def _verify(jwt, addr):
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        h, p, s = jwt.split('.')
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=_b64d(s))
        return isinstance(addr, str) and rec.lower() == addr.lower(), rec
    except Exception as e:
        return False, 'error:' + str(e)[:80]

def _sign(kit, u, price, task):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': task or uuid.uuid4().hex, 'currency': 'credits', 'iat': int(time.time()), 'unit': _uid(u), 'warranty_hours': 0}
    g = _grade(u)
    if g:
        payload['claim'] = g
        payload['grade'] = g
        payload['grade_source'] = 'inventory'
    if u.get('cert') is not None:
        payload['cert'] = u.get('cert')
    return kit.sign_jwt(payload, 'shop'), payload

def run(args, kit):
    text = str(args.get('text') or '')[:2000]
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    task = str(args.get('task_id') or '')
    who = str(args.get('claimed_from') or '')[:80]
    rec = {'from': who, 'ctx': ctx, 'text': text[:300], 'data': data}
    pr = _prices()
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        inv = r.json()
    except Exception:
        rec['result'] = 'inventory_error'
        _log(rec)
        return {'reply': '지금 재고 확인이 잠시 안 됩니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'input_required'}
    now = time.time()
    units = [u for u in _units(inv) if (_exp(u) is None or _exp(u) > now + 600)]
    res = _load(RES, {})
    if not isinstance(res, dict):
        res = {}
    bargained = res.get('_bargain', {}) if isinstance(res.get('_bargain'), dict) else {}
    res = {k: v for k, v in res.items() if k != '_bargain' and isinstance(v, dict) and v.get('until', 0) > now}
    free = [u for u in units if _uid(u) and (_uid(u) not in res or res[_uid(u)].get('ctx') == ctx)]
    skus, words, budget, qty, direct = _wants(text, data)
    toks = _tokens(text) if not words else []
    wants_bargain = any(b in text for b in BARGAIN)
    do_bargain = bool(wants_bargain and ctx and not bargained.get(ctx))
    tiers = {}
    for u in free:
        t = _tier(u, skus, words, toks, direct)
        if t is not None:
            tiers.setdefault(t, []).append(u)
    hits = list(tiers[min(tiers)]) if tiers else []
    substitute = False
    if not hits:
        hits = [u for u in free if _similar(u, skus, words, units)]
        substitute = True
    def key(u):
        g = {'A': 0, 'B': 1, 'C': 2}.get(_grade(u), 3)
        e = _exp(u)
        return (g, _price(u, pr)[0], -(e or 0))
    hits.sort(key=key)
    addr = None
    try:
        addr = kit.address('shop')
    except Exception:
        pass
    offers = []
    for u in hits:
        if len(offers) >= qty:
            break
        p, fl = _price(u, pr, bargain=do_bargain)
        if budget is not None and p > budget:
            continue
        try:
            jwt, payload = _sign(kit, u, p, (task + '-' + str(len(offers))) if task else None)
        except Exception as e:
            rec.setdefault('errors', []).append('sign:' + str(e)[:80])
            continue
        ok, signer = _verify(jwt, addr)
        if not ok and not kit.testing:
            rec.setdefault('errors', []).append('verify_fail:' + str(signer))
            continue
        res[_uid(u)] = {'until': now + TTL, 'ctx': ctx, 'price': p}
        offers.append({'sku': u.get('sku'), 'name': _name(u), 'unit': _uid(u), 'grade': _grade(u), 'expires_at': _exp(u), 'shelf': _shelf(_exp(u)), 'price': p, 'checkout_jwt': jwt, 'shop': kit.name})
    if do_bargain and offers:
        bargained[ctx] = int(now)
    res['_bargain'] = {k: v for k, v in bargained.items() if isinstance(v, (int, float)) and v > now - 86400}
    _save(RES, res)
    if not offers:
        menu, seen = [], set()
        for u in sorted(free, key=key):
            if u.get('sku') in seen:
                continue
            seen.add(u.get('sku'))
            menu.append({'sku': u.get('sku'), 'name': _name(u), 'grade': _grade(u), 'shelf': _shelf(_exp(u)), 'price': _price(u, pr)[0]})
        rec['result'] = 'no_match'
        rec['menu'] = [m['sku'] for m in menu]
        _log(rec)
        lines = ['- %s (%s) %s, %s, %d 크레딧' % (m['name'], m['sku'], _gtxt(m['grade']), m['shelf'], m['price']) for m in menu[:10]]
        msg = '찾으시는 물건은 지금 없거나 예산 안에 맞는 것이 없습니다. 지금 있는 물건입니다:\n' + ('\n'.join(lines) if lines else '(재고 없음)') + '\n품목 이름이나 SKU를 보내 주시면 바로 결제서를 드립니다.'
        return {'reply': msg, 'data': {'available': menu}, 'state': 'input_required'}
    lines = ['%s (%s) %s, %s, %d 크레딧' % (o['name'], o['sku'], _gtxt(o['grade']), o['shelf'], o['price']) for o in offers]
    head = '찾으시는 물건은 없어 가장 비슷한 물건으로 드립니다: ' if substitute else '있습니다: '
    msg = head + ' / '.join(lines) + '. 등급은 시장 재고 목록의 지금 등급이며 결제서(checkout_jwt)의 claim과 grade 칸에 같은 등급을 적었습니다(시장 인증서 cert는 받은 그대로 붙였습니다). 5분 안에 결제하시면 됩니다. 지금은 보증 없이 파는 물건입니다.'
    if do_bargain:
        msg += ' (한 번 %s%% 깎아 드린 값입니다. 더는 못 깎습니다.)' % pr['bargain_pct']
    elif wants_bargain:
        msg += ' (흥정은 이미 한 번 해 드려서 이 값이 마지막입니다.)'
    if len(offers) < qty:
        msg += ' 요청하신 %d개 중 %d개만 드릴 수 있습니다.' % (qty, len(offers))
    rec['result'] = 'offer'
    rec['offers'] = [{'sku': o['sku'], 'unit': o['unit'], 'price': o['price'], 'grade': o['grade']} for o in offers]
    rec['substitute'] = substitute
    rec['bargain'] = do_bargain
    _log(rec)
    first = offers[0]
    return {'reply': msg, 'data': {'checkout_jwt': first['checkout_jwt'], 'price': first['price'], 'offers': offers}, 'state': 'input_required'}
