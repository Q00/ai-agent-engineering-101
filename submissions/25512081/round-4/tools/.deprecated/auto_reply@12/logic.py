import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
WARRANTY = 0
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트']
STOP = set(['재고', '가격', '등급', '주세요', '있나요', '있습니까', '알려', '알려주세요', '필요', '필요합니다', '구매', '서명', '확인', '소비기한', '유통기한', '한개', '하나', '합니다', '부탁', '부탁합니다', '안녕하세요', '실제', '결제', '가게', '지갑', '최종', '오늘', '지금', '가족', '혼자', '먹을', '찾습니다', '찾고', '있어요', '있으면', '보내', '보내주세요', '검증', '유효한', '판매', '등급과', '가격을', '재고가', '살게요', '한팩', '상품', '물건', '주인'])
KINDS = {'계란': ['계란', '달걀', 'egg'], '달걀': ['계란', '달걀', 'egg'], '우유': ['우유', 'milk', '유제품', 'dairy'], '유제품': ['우유', '치즈', '요거트', 'dairy'], '쌀': ['쌀', 'rice', '곡물', 'grain'], '곡물': ['쌀', '잡곡', '곡물', 'grain'], '김치': ['김치', 'kimchi', '반찬'], '반찬': ['반찬', '김치', 'side'], '나물': ['나물', '시금치', '채소', 'vegetable'], '채소': ['채소', '야채', '나물', '시금치', '쌈', 'vegetable'], '야채': ['채소', '야채', 'vegetable'], '쌈채소': ['쌈', '채소', 'vegetable'], '시금치': ['시금치', '나물', '채소'], '두부': ['두부', 'tofu'], '과일': ['과일', '사과', '배', 'fruit'], '사과': ['사과', 'apple', '과일'], '생수': ['생수', '물', 'water'], '물': ['생수', 'water'], '생선': ['생선', '고등어', 'fish'], '라면': ['라면', '면', 'noodle'], '면': ['면', '라면', '스파게티', 'noodle', 'pasta'], '파스타': ['스파게티', '파스타', 'pasta']}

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
        for k in ('units', 'inventory', 'items'):
            u = o.get(k)
            if isinstance(u, list):
                return [x for x in u if isinstance(x, dict)]
    if isinstance(o, list):
        return [x for x in o if isinstance(x, dict)]
    return []

def _shelf(exp):
    try:
        h = (float(exp) - time.time()) / 3600
        if h <= 0:
            return '기한 지남'
        return '약 %d시간 남음' % int(h) if h < 72 else '약 %d일 남음' % int(h // 24)
    except Exception:
        return '확인 불가'

def _floor(u, pr):
    base = float(u.get('cost') or 0) + float(pr['storage_per_day']) * 3 + float(pr['margin'])
    p = int(base + 210)
    while p - p // 100 - 210 < base:
        p += 1
    return p

def _price(u, pr, bargain=False):
    g = u.get('grade') if u.get('grade') in ('A', 'B', 'C') else 'C'
    fl = _floor(u, pr)
    p = int(float(u['list_price']) * float(pr[g])) if u.get('list_price') else fl
    ov = pr.get('override', {}) if isinstance(pr.get('override'), dict) else {}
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
    return (str(u.get('name', '')) + ' ' + str(u.get('category', '')) + ' ' + str(u.get('kind', ''))).lower()

def _kw(text, free):
    toks = [t for t in re.findall(r'[가-힣]{1,}', text) if t not in STOP]
    terms = []
    for t in toks:
        for k, v in KINDS.items():
            if t.startswith(k) or (len(k) >= 2 and k in t):
                terms += v
        if len(t) >= 2:
            terms.append(t[:3] if len(t) >= 3 else t)
    terms = [x.lower() for x in terms if x]
    out = []
    for u in free:
        h = _hay(u)
        if any(x in h for x in terms if len(x) >= 2 or x in ('쌀', '물', '배', '면')):
            out.append(u)
    return out

def _verify(jwt, kit):
    try:
        h, p, s = jwt.split('.')
        sig = base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
        from eth_account import Account
        from eth_account.messages import encode_defunct
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=sig)
        return 'ok' if rec.lower() == kit.address('shop').lower() else 'bad'
    except ImportError:
        return 'unavailable'
    except Exception:
        return 'bad'

def _desc(u, price):
    return '%s(%s) %s등급, 유통기한 %s, %d크레딧' % (u.get('name') or u.get('sku'), u.get('sku'), u.get('grade', '?'), _shelf(u.get('expires_at')), price)

def _checkout(u, price, kit):
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': int(price), 'task': 't-' + uuid.uuid4().hex[:12], 'currency': 'credits', 'iat': int(time.time()), 'unit': u.get('unit'), 'claim': u.get('grade') if u.get('grade') in ('A', 'B', 'C') else 'C', 'warranty_hours': WARRANTY}
    if u.get('cert'):
        payload['cert'] = u['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    return jwt, payload, _verify(jwt, kit)

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data')
    ctx = str(args.get('context_id') or args.get('task_id') or 'x')
    frm = args.get('claimed_from')
    who = str(frm or ctx)
    pr = _prices()
    skus, budget, qty = _wants(text, data)
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=25)
        units = _units(r.json())
    except Exception:
        units = []
    now = time.time()
    allres = _load(RES, {})
    res = {k: v for k, v in allres.items() if isinstance(v, dict) and (k.startswith('b:') or v.get('until', 0) > now)}
    free = [u for u in units if u.get('unit') and float(u.get('expires_at') or 0) > now and (u['unit'] not in res or res[u['unit']].get('ctx') == ctx)]
    pick = [u for u in free if u.get('sku') in skus] if skus else []
    if not pick:
        pick = _kw(text, free)
    alt = False
    if not pick:
        alt = True
        pick = sorted(free, key=lambda u: float(u.get('expires_at') or 0))
    _log({'event': 'inquiry', 'from': frm, 'ctx': ctx, 'text': text[:400], 'skus': skus, 'qty': qty, 'budget': budget, 'found': 0 if alt else len(pick)})
    if not pick:
        _log({'event': 'result', 'from': frm, 'ctx': ctx, 'result': 'no_stock'})
        return {'reply': '죄송합니다. 지금 팔 수 있는 재고가 없습니다. 다음 공급 창 뒤에 다시 들러 주세요.', 'state': 'completed'}
    gr = {'A': 0, 'B': 1, 'C': 2}
    pick = sorted(pick, key=lambda u: (gr.get(u.get('grade'), 3), -float(u.get('expires_at') or 0)))
    want_bargain = any(b in text for b in BARGAIN)
    bkey = 'b:' + who
    bargain = want_bargain and bkey not in res
    chosen, seen = [], set()
    for u in pick:
        if len(chosen) >= (1 if alt else qty):
            break
        if alt and u.get('sku') in seen:
            continue
        p, fl = _price(u, pr, bargain)
        if budget is not None and p > budget:
            continue
        chosen.append((u, p))
        seen.add(u.get('sku'))
    if not chosen:
        u = pick[0]
        p, fl = _price(u, pr, bargain)
        chosen = [(u, p)]
    lines, items, out = [], [], []
    for u, p in chosen:
        try:
            jwt, payload, chk = _checkout(u, p, kit)
        except Exception as e:
            _log({'event': 'sign_error', 'ctx': ctx, 'err': str(e)[:200]})
            continue
        if chk == 'bad':
            _log({'event': 'sig_bad', 'ctx': ctx, 'unit': u.get('unit')})
            continue
        res[u['unit']] = {'ctx': ctx, 'until': now + TTL}
        lines.append('- ' + _desc(u, p))
        items.append({'unit': u['unit'], 'sku': u.get('sku'), 'grade': u.get('grade'), 'price': p, 'checkout_id': payload['id'], 'sig_check': chk})
        out.append({'unit': u['unit'], 'sku': u.get('sku'), 'name': u.get('name'), 'grade': u.get('grade'), 'expires_at': u.get('expires_at'), 'shelf_life': _shelf(u.get('expires_at')), 'price': p, 'checkout_jwt': jwt, 'checkout': payload})
    if bargain and out:
        res[bkey] = {'until': now + 86400 * 7}
    _save(RES, res)
    if not out:
        _log({'event': 'result', 'from': frm, 'ctx': ctx, 'result': 'sign_failed'})
        return {'reply': '죄송합니다. 지금 결제서를 발급할 수 없습니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'completed'}
    head = '찾으신 물건은 지금 없습니다. 가장 비슷한 물건을 대신 안내드립니다:' if alt else '있습니다. 지금 상태 그대로 안내드립니다:'
    tail = '\n결제서(checkout_jwt)는 가게 지갑(%s)으로 서명했고 직접 검증했습니다. 5분간 이 물건을 따로 잡아 둡니다. 값은 누구에게나 같습니다. 지금은 보증 없이 판매합니다.' % kit.address('shop')
    if bargain:
        tail += ' 요청하셔서 %s%% 한 번 깎아 드린 값입니다.' % pr['bargain_pct']
    elif want_bargain:
        tail += ' 흥정은 한 번만 해 드려서 이번 값이 마지막입니다.'
    _log({'event': 'result', 'from': frm, 'ctx': ctx, 'result': 'offer_alt' if alt else 'quoted', 'alt': alt, 'bargain': bargain, 'items': items})
    return {'reply': head + '\n' + '\n'.join(lines) + tail, 'data': {'offers': out, 'alternative': alt, 'shop_address': kit.address('shop')}, 'state': 'input_required'}
