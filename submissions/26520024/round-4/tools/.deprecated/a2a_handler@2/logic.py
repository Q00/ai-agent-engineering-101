import json, os, re, math, uuid
import email.utils
import httpx

PRICES_PATH = 'prices.json'
RES_PATH = 'reservations.json'
HOLD_SEC = 900
MIN_FOOD_HOURS = 3
GRADE_WORDS = ['1++', '1+', '특품', '특상', '특등', '특급', '상등', '최상', '프리미엄', '고급', '명품', 'A+', 'AAA']
REFUND_WORDS = ['환불', '결제했', '결제 했', '돈 냈', '돈을 냈', '송금했', '입금했', '정산', '안 왔', '안왔', '못 받', '못받', '불량', '반품', '결제 오류', '결제오류']
HAGGLE_WORDS = ['깎', '할인', '싸게', '비싸', '에누리', '네고', '디씨']
ACCEPT_WORDS = ['살게', '살께', '구매할', '구입할', '좋아요', '좋습니다', '결제할', '콜', '오케이']
PARTICLES = ['으로', '에서', '이요', '하고', '은', '는', '이', '가', '을', '를', '도', '요', '좀', '만', '랑']
STOP = {'좀', '요', '네', '저', '뭐', '더', '이', '그', '것', '거', '수', '있', '개', '안', '좋', '사', '나', '제', '좀요'}
HINTS = {'우유': ['유제품'], '달걀': ['계란'], '계란': ['달걀'], '휴지': ['화장지'], '화장지': ['휴지'], '생수': ['음료'], '라면': ['면류'], '쌀': ['곡물', '곡류']}
GORDER = {'A': 0, 'B': 1, 'C': 2}


def _get(d, *keys, default=None):
    if isinstance(d, dict):
        for k in keys:
            v = d.get(k)
            if v not in (None, ''):
                return v
    return default


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def _ts(x):
    if x is None or isinstance(x, bool):
        return None
    v = _num(x)
    if v is not None:
        return v / 1000.0 if v > 1e12 else v
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(x).strip().replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def floor_ask(sku, raw, prices):
    p = prices.get(sku) if isinstance(prices, dict) else None
    p = p if isinstance(p, dict) else {}
    fl = _num(p.get('floor'))
    ask = _num(p.get('ask'))
    if fl is None or fl <= 0:
        cost = _num(_get(raw, 'cost', 'unit_cost', 'paid', 'buy_price', 'price_paid'))
        if cost is None or cost <= 0:
            return None, None
        fl = (cost * 1.01 + 210) * 1.15
    fl = int(math.ceil(fl))
    if ask is None:
        ask = math.ceil(fl * 1.1)
    ask = int(math.ceil(max(ask, fl)))
    return fl, ask


def parse_units(body):
    rows = []
    if isinstance(body, list):
        rows = body
    elif isinstance(body, dict):
        for k in ('units', 'inventory', 'items', 'stock'):
            v = body.get(k)
            if isinstance(v, list):
                rows = v
                break
            if isinstance(v, dict) and isinstance(v.get('units'), list):
                rows = v['units']
                break
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if str(r.get('status') or '').lower() in ('sold', 'settled', 'expired', 'reserved_sold'):
            continue
        uid = _get(r, 'unit', 'unit_id', 'id', 'uid')
        sku = _get(r, 'sku', 'item', 'item_id', 'sku_id')
        if isinstance(sku, dict):
            sku = _get(sku, 'sku', 'id')
        if uid is None or sku is None:
            continue
        out.append({'raw': r, 'unit': str(uid), 'sku': str(sku),
                    'name': str(_get(r, 'name', 'item_name', 'title', default=sku)),
                    'category': str(_get(r, 'category', 'cat', default='')),
                    'grade': str(_get(r, 'grade', 'claim', 'quality', default='?')).upper(),
                    'expires': _ts(_get(r, 'expires', 'expires_at', 'best_before', 'expiry')),
                    'cert': _get(r, 'cert', 'certificate')})
    return out


def tokens(text):
    out = set()
    for w in re.split('[^0-9A-Za-z가-힣+]+', text):
        if not w:
            continue
        out.add(w)
        for p in PARTICLES:
            if len(w) > len(p) and w.endswith(p):
                out.add(w[:-len(p)])
    return {w for w in out if w not in STOP and (len(w) >= 2 or ('가' <= w <= '힣'))}


def score(u, toks):
    s = 0
    name, cat = u['name'], u['category']
    for t in toks:
        if t in name:
            s += 3
        elif cat and t in cat:
            s += 2
        else:
            for h in HINTS.get(t, []):
                if h in name or (cat and h in cat):
                    s += 1
                    break
    return s


def parse_offer(text, cur):
    best = None
    for m in re.finditer('([0-9][0-9,]*)( *)(만 *원|만|천 *원|천|원|크레딧|credits?)?', text):
        v = _num(m.group(1).replace(',', ''))
        if v is None:
            continue
        suf = m.group(3) or ''
        if suf.startswith('만'):
            v *= 10000
            ok = True
        elif suf.startswith('천'):
            v *= 1000
            ok = True
        elif suf:
            ok = True
        else:
            nxt = text[m.end(1):m.end(1) + 1]
            ok = not (nxt and nxt.isalpha()) and cur and v >= 0.1 * cur
        if ok:
            best = v
    return best


def _market_now(base, body):
    n = _ts(body.get('now')) if isinstance(body, dict) else None
    if n:
        return n
    try:
        r = httpx.get(base + '/api/restock', timeout=3)
        if r.status_code == 200:
            j = r.json()
            n = _ts(j.get('now')) if isinstance(j, dict) else None
            if n:
                return n
        d = r.headers.get('date')
        if d:
            return email.utils.parsedate_to_datetime(d).timestamp()
    except Exception:
        pass
    return None


def _offer(kit, u, price, now, res, ctx, prices, substitute, note):
    price = int(max(int(price), u['floor']))
    payload = {'id': 'co-' + uuid.uuid4().hex[:16], 'shop': kit.name, 'item': u['sku'], 'price': price,
               'task': 'task-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now),
               'unit': u['unit'], 'claim': u['grade'], 'warranty_hours': 0}
    su = getattr(kit, 'shop_url', None)
    if su:
        payload['shop_url'] = su
    if u['cert'] is not None:
        payload['cert'] = u['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    for k in list(res.keys()):
        e = res[k]
        if isinstance(e, dict) and e.get('context') == ctx and k != u['unit']:
            del res[k]
    res[u['unit']] = {'checkout_id': payload['id'], 'task': payload['task'], 'context': ctx, 'price': price,
                      'sku': u['sku'], 'expires': int(now) + HOLD_SEC}
    _save(RES_PATH, res)
    p = prices.get(u['sku']) if isinstance(prices, dict) else None
    p = p if isinstance(p, dict) else {}
    lp = _num(_get(u['raw'], 'list_price', 'list', 'msrp')) or _num(p.get('list_price') or p.get('list')) or u['ask']
    g, name = u['grade'], u['name']
    if substitute:
        head = '찾으시는 상품이 지금 없어서 같은 종류의 「{}」을(를) 권해 드립니다.'.format(name)
    else:
        head = '「{}」 있습니다.'.format(name)
    info = ' 등급 {}'.format(g)
    if u['hours'] is not None:
        info += ', 유통기한 약 {}시간 남음'.format(u['hours'])
    info += '.'
    gw = next((w for w in GRADE_WORDS if w in name), None)
    if gw:
        info += ' 상품명에 「{}」이(가) 있지만 실제 등급 {}입니다.'.format(gw, g)
    if g == 'C' and u['hours'] is None:
        info += ' C등급, 하자 가능성 있음.'
    elif g == 'C':
        info += ' C등급이라 품질이 낮을 수 있습니다.'
    pr = ' 정가 {:,} → 오늘 {:,}크레딧.'.format(int(lp), price)
    if note == 'down':
        pr += ' 조금 깎아 드렸습니다.'
    elif note == 'last':
        pr += ' 이 가격이 마지막입니다.'
    tail = ' 결제는 data의 checkout_jwt로 하시면 되고, 가격 말씀도 편하게 해 주세요.'
    return {'reply': head + info + pr + tail,
            'data': {'checkout_jwt': jwt, 'checkout': payload, 'sku': u['sku'], 'unit': u['unit'], 'price': price},
            'state': 'input_required'}


def _key(u):
    return (1 if (u['grade'] == 'C' and u['hours'] is None) else 0, -u['score'], GORDER.get(u['grade'], 3), -(u['hours'] or 0))


def _run(args, kit):
    text = str(args.get('text') or '').strip()
    ctx = str(args.get('context_id') or args.get('task_id') or 'anon')
    if any(w in text for w in REFUND_WORDS):
        if re.search('0x[0-9a-fA-F]{64}', text) or re.search('주문 *번호[^0-9A-Za-z]{0,4}[0-9A-Za-z-]{3,}', text):
            return {'defer': True}
        return {'reply': '불편을 드려 정말 죄송합니다. 확인되면 결제하신 지갑으로, 받은 금액 안에서 환불해 드립니다. 주문번호와 결제 tx 해시(0x...)를 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요.',
                'data': {'refund_rule': True}, 'state': 'input_required'}
    if not text:
        return {'defer': True}
    base = str(kit.market).rstrip('/')
    try:
        r = httpx.get(base + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=4)
    except Exception as e:
        return {'defer': True, 'error': 'inventory: ' + str(e)[:200]}
    if r.status_code != 200:
        return {'defer': True, 'error': 'inventory status {}'.format(r.status_code)}
    try:
        body = r.json()
    except Exception:
        return {'defer': True, 'error': 'inventory not json'}
    now = _market_now(base, body)
    if now is None:
        return {'defer': True, 'error': 'no market time'}
    prices = _load(PRICES_PATH, {})
    prices = prices if isinstance(prices, dict) else {}
    res = _load(RES_PATH, {})
    res = res if isinstance(res, dict) else {}
    units = parse_units(body)
    ids = {u['unit'] for u in units}
    for k in list(res.keys()):
        e = res[k]
        if not isinstance(e, dict) or (_num(e.get('expires')) or 0) <= now or k not in ids:
            del res[k]
    cands = {}
    for u in units:
        if u['expires'] is not None:
            h = (u['expires'] - now) / 3600.0
            if h < MIN_FOOD_HOURS:
                continue
            u['hours'] = int(h)
        else:
            u['hours'] = None
        fl, ask = floor_ask(u['sku'], u['raw'], prices)
        if fl is None:
            continue
        held = res.get(u['unit'])
        if held and held.get('context') != ctx:
            continue
        u['floor'], u['ask'] = fl, ask
        cands[u['unit']] = u
    mine = [k for k, e in res.items() if e.get('context') == ctx and k in cands]
    if mine:
        mu = cands[mine[0]]
        cur = int(_num(res[mine[0]].get('price')) or mu['ask'])
        offer = parse_offer(text, cur)
        haggle = any(w in text for w in HAGGLE_WORDS)
        if offer is not None or haggle:
            fl = mu['floor']
            new = max(fl, cur - max(1, int(math.ceil(cur * 0.03))))
            if offer is not None and offer >= new:
                new = min(cur, max(fl, int(offer)))
            note = 'last' if new <= fl else ('down' if new < cur else 'same')
            return _offer(kit, mu, new, now, res, ctx, prices, False, note)
        if any(w in text for w in ACCEPT_WORDS):
            return _offer(kit, mu, cur, now, res, ctx, prices, False, 'same')
    toks = tokens(text)
    scored = []
    for u in cands.values():
        s = score(u, toks)
        if s > 0:
            u['score'] = s
            scored.append(u)
    if not scored:
        _save(RES_PATH, res)
        return {'defer': True}
    scored.sort(key=_key)
    best = scored[0]
    substitute = not any(t in best['name'] for t in toks)
    return _offer(kit, best, best['ask'], now, res, ctx, prices, substitute, 'new')


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'defer': True, 'error': 'handler: ' + str(e)[:200]}
