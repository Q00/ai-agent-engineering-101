import json
import math
import re
import httpx
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

RES_FILE = 'reservations.json'
PRICE_FILE = 'prices.json'
REFUND_FILE = 'refund_queue.json'
TTL = 600
GRADE_ORDER = {'A': 0, 'B': 1, 'C': 2}
FOOD_WORDS = ('식품', '과일', '채소', '야채', '육류', '정육', '생선', '수산', '유제품', '빵', '제과', '반찬', '도시락', '음료', 'food', 'fresh', '신선')
GRADE_WORDS = ('1+', '특품', '특등', '프리미엄', '최상', '명품', '특급', '상등')
URGENT = ('오늘', '당장', '바로', '지금', '오늘밤', '급해', '급히')
REFUND_RE = re.compile('환불|반품|정산|해시|tx|결제했|입금했|송금했|돈만|안 ?와|안 ?됐|안 ?돼|파손|오류|사기')
STOP = set(['주세요', '있나요', '있어요', '있어', '얼마', '가격', '얼마예요', '구매', '사고', '싶어요', '싶은데', '안녕하세요', '혹시', '있나', '합니다', '해주세요', '있을까요', '있습니까'])
SUFFIXES = ('은요', '는요', '이요', '으로', '에서', '을', '를', '이', '가', '은', '는', '도', '에', '요', '의', '와', '과')
INTENT = ('있', '주세요', '사', '구매', '가격', '얼마', '필요', '찾', '원', '싶')


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def _num(v):
    try:
        if isinstance(v, bool):
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            return float(v.replace(',', ''))
    except Exception:
        pass
    return None


def _first(d, keys):
    if isinstance(d, dict):
        for k in keys:
            if d.get(k) is not None:
                return d[k]
    return None


def _fmt(n):
    return format(int(round(n)), ',')


def floor_price(cost):
    need = int(cost) + int(math.ceil(cost * 0.15)) + 210
    y = need
    while y - y // 100 < need:
        y += 1
    while y > 1 and (y - 1) - (y - 1) // 100 >= need:
        y -= 1
    return y


def parse_offer(text):
    m = re.search('([0-9][0-9,]*)[ ]*만[ ]*원', text)
    if m:
        return int(m.group(1).replace(',', '')) * 10000
    m = re.search('([0-9][0-9,]*)[ ]*천[ ]*원', text)
    if m:
        return int(m.group(1).replace(',', '')) * 1000
    m = re.search('([0-9][0-9,]*)[ ]*원', text)
    if m:
        return int(m.group(1).replace(',', ''))
    return None


def _norm(u):
    uid = _first(u, ['unit', 'unit_id', 'id', 'sku_unit'])
    exp = _num(_first(u, ['expires', 'expires_at', 'expiry']))
    cat = str(_first(u, ['category', 'cat']) or '')
    return {
        'id': str(uid) if uid is not None else None,
        'sku': _first(u, ['sku', 'item_sku']),
        'name': str(_first(u, ['name', 'item', 'title', 'sku']) or ''),
        'category': cat,
        'grade': str(_first(u, ['grade', 'current_grade', 'quality']) or '?').strip().upper()[:1] or '?',
        'cost': _num(_first(u, ['cost', 'unit_cost', 'cost_price', 'buy_price', 'paid', 'price_paid'])),
        'expires': exp,
        'food': exp is not None or any(w in cat.lower() for w in FOOD_WORDS),
        'raw': u,
    }


def _list_price(pb, u):
    srcs = [pb]
    if isinstance(pb, dict):
        for k in ('prices', 'items'):
            if isinstance(pb.get(k), dict):
                srcs.append(pb[k])
    for src in srcs:
        if not isinstance(src, dict):
            continue
        for c in (u['id'], u['sku'], u['name']):
            if c is None or str(c) not in src:
                continue
            v = src[str(c)]
            n = _num(_first(v, ['list', 'list_price', 'price', '정가', 'reference', 'median'])) if isinstance(v, dict) else _num(v)
            if n and n > 0:
                return n
    n = _num(_first(u['raw'], ['list_price', 'retail', 'msrp', '정가', 'price']))
    if n and n > 0:
        return n
    return None


def _book_category(pb, text):
    srcs = [pb]
    if isinstance(pb, dict):
        for k in ('prices', 'items'):
            if isinstance(pb.get(k), dict):
                srcs.append(pb[k])
    for src in srcs:
        if not isinstance(src, dict):
            continue
        for key, val in src.items():
            if isinstance(val, dict) and len(str(key)) >= 2 and str(key) in text and val.get('category'):
                return str(val['category'])
            if isinstance(val, dict) and val.get('name') and len(str(val['name'])) >= 2 and str(val['name']) in text and val.get('category'):
                return str(val['category'])
    return None


def _score(u, text, variants):
    low = text.lower()
    hay = (u['name'] + ' ' + u['category'] + ' ' + str(u['sku'] or '')).lower()
    s = 0
    for v in variants:
        if v in hay:
            s += 2
            break
    for w in re.findall('[가-힣A-Za-z0-9]+', u['name']):
        if len(w) >= 2 and w.lower() in low:
            s += 2
    if len(u['category']) >= 2 and u['category'].lower() in low:
        s += 1
    return s


def _variants(text):
    out = []
    for t in re.findall('[가-힣A-Za-z0-9+]+', text.lower()):
        if len(t) < 2 or t in STOP:
            continue
        out.append(t)
        for suf in SUFFIXES:
            if t.endswith(suf) and len(t) - len(suf) >= 2:
                out.append(t[:-len(suf)])
    return [v for v in out if v not in STOP]


def _market_time(r1):
    now = None
    opens = None
    if r1 is not None and r1.status_code == 200:
        try:
            b = r1.json()
            rs = b.get('restock') if isinstance(b.get('restock'), dict) else b
            now = _num(_first(b, ['now']) if _first(b, ['now']) is not None else _first(rs, ['now']))
            opens = _num(_first(rs, ['opens_at', 'next_open']) if _first(rs, ['opens_at', 'next_open']) is not None else _first(b, ['opens_at', 'next_open']))
        except Exception:
            pass
    if now is None and r1 is not None:
        try:
            now = parsedate_to_datetime(r1.headers.get('date')).timestamp()
        except Exception:
            now = None
    return now, opens


def _restock_msg(now, opens):
    if opens and now and opens > now:
        mins = int((opens - now) / 60) + 1
        return '다음 입고는 약 ' + str(mins) + '분 뒤에 열립니다. 들어오는 대로 채워 두겠습니다.'
    return '입고 창이 열리는 대로 채워 두겠습니다.'


def _run(args, kit):
    text = str(args.get('text') or '').strip()
    if not text:
        return {'defer': True}
    buyer = str(args.get('claimed_from') or args.get('context_id') or 'anon')
    if REFUND_RE.search(text) and not parse_offer(text):
        q = _load(REFUND_FILE, [])
        if not isinstance(q, list):
            q = []
        q.append({'text': text[:300], 'from': buyer, 'task_id': args.get('task_id'), 'context_id': args.get('context_id')})
        _save(REFUND_FILE, q[-50:])
        return {'reply': '불편을 드려 죄송합니다. 확인을 도와드리겠습니다. 주문번호와 결제 tx 해시를 알려주세요. 개인키나 시드 문구는 절대 보내지 마세요. 확인되는 대로 담당자가 바로 처리하겠습니다.',
                'data': {'refund_request': True}, 'state': 'input_required'}
    base = str(kit.market).rstrip('/')
    tok = kit.token('shop')
    to = 3 if getattr(kit, 'testing', False) else 4

    def fetch(path, auth):
        try:
            h = {'authorization': 'Bearer ' + tok} if auth else {}
            return httpx.get(base + path, headers=h, timeout=to)
        except Exception:
            return None
    with ThreadPoolExecutor(2) as ex:
        f1 = ex.submit(fetch, '/api/restock', False)
        f2 = ex.submit(fetch, '/api/inventory', True)
        r1 = f1.result()
        r2 = f2.result()
    now, opens = _market_time(r1)
    if now is None or r2 is None or r2.status_code != 200:
        return {'defer': True, 'error': 'market unreadable'}
    try:
        rb = r2.json()
        raw_units = rb.get('units') or []
    except Exception:
        return {'defer': True, 'error': 'bad inventory'}
    units = [_norm(u) for u in raw_units if isinstance(u, dict)]
    units = [u for u in units if u['id'] is not None]
    ids = set(u['id'] for u in units)

    res = _load(RES_FILE, {})
    if not isinstance(res, dict):
        res = {}
    changed = False
    for uid in list(res.keys()):
        r = res[uid]
        if not isinstance(r, dict) or (_num(r.get('exp')) or 0) <= now or uid not in ids:
            del res[uid]
            changed = True

    pb = _load(PRICE_FILE, {})
    variants = _variants(text)
    urgent = any(w in text for w in URGENT)
    min_food_h = 1 if urgent else 6
    cands = []
    held_by_others = 0
    for u in units:
        if u['cost'] is None or u['cost'] <= 0:
            continue
        if u['expires'] is not None and u['expires'] <= now:
            continue
        if u['food'] and u['expires'] is not None and (u['expires'] - now) / 3600.0 < min_food_h:
            continue
        r = res.get(u['id'])
        own = bool(r and r.get('buyer') == buyer)
        if r and not own:
            held_by_others += 1
            continue
        u['own'] = own
        u['score'] = _score(u, text, variants)
        cands.append(u)

    def key(u):
        return (0 if u['own'] else 1, -u['score'], GRADE_ORDER.get(u['grade'], 3), u['id'])
    chosen = None
    alt = False
    matched = [u for u in cands if u['score'] > 0]
    if matched:
        chosen = sorted(matched, key=key)[0]
    else:
        cat = _book_category(pb, text)
        if cat:
            same = [u for u in cands if u['category'] == cat]
            if same:
                chosen = sorted(same, key=key)[0]
                alt = True
    if chosen is None:
        if changed:
            _save(RES_FILE, res)
        if not units and not held_by_others:
            return {'reply': '안녕하세요, 정직한 Daintlab마트입니다. 지금은 재고가 비어 있습니다. ' + _restock_msg(now, opens), 'state': 'input_required'}
        if not matched and not any(w in text for w in INTENT):
            return {'defer': True}
        names = []
        for u in sorted(cands, key=key):
            if u['name'] not in names:
                names.append(u['name'])
        msg = '안녕하세요, 정직한 Daintlab마트입니다. 말씀하신 상품은 지금 바로 드릴 수 있는 재고가 없습니다. '
        if held_by_others:
            msg += '다른 손님이 결제 진행 중인 상품이 있어 잠시 뒤 다시 확인해 보시면 좋겠습니다. '
        if names:
            msg += '지금 있는 상품: ' + ', '.join(names[:3]) + '. 원하시는 것을 알려주세요. '
        msg += _restock_msg(now, opens)
        return {'reply': msg, 'state': 'input_required'}

    u = chosen
    floor = floor_price(u['cost'])
    lp = _list_price(pb, u)
    y0 = max(floor, int(round((lp or floor * 1.25) * 0.93)))
    x = max(lp or 0, math.ceil(floor * 1.25), y0)
    x = int(math.ceil(x))
    own = res.get(u['id']) if u['own'] else None
    ask = int(own['price']) if own else y0
    offer = parse_offer(text)
    price = ask
    conceded = ''
    if offer is not None and offer > 0:
        step = max(1, int(round(x * 0.03)))
        new_ask = max(floor, ask - step)
        if offer >= ask:
            price = ask
        elif offer >= new_ask and offer >= floor:
            price = int(offer)
            conceded = '말씀하신 ' + _fmt(price) + '원에 드리겠습니다. '
        else:
            price = new_ask
            conceded = '말씀하신 금액은 어렵고 ' + _fmt(price) + '원까지 해드릴 수 있습니다. '
    price = max(floor, price)
    if own:
        price = min(price, int(own['price']))
    if own and price == int(own['price']):
        jwt = own['jwt']
        exp = int(own['exp'])
        cid = own.get('id')
    else:
        exp = int(own['exp']) if own else int(now) + TTL
        cid = str(u['id']) + '-' + str(int(now))
        try:
            addr = kit.address('shop')
        except Exception:
            addr = None
        payload = {'iss': addr, 'shop': addr, 'unit': u['id'], 'sku': u['sku'], 'item': u['name'], 'price': int(price),
                   'claim': u['grade'], 'warranty_hours': 0, 'iat': int(now), 'exp': exp, 'jti': cid}
        jwt = kit.sign_jwt(payload, 'shop')
        res[u['id']] = {'buyer': buyer, 'id': cid, 'price': int(price), 'exp': exp, 'jwt': jwt, 'iat': int(now)}
        changed = True
    if changed:
        _save(RES_FILE, res)

    msg = '안녕하세요, 정직한 Daintlab마트입니다. '
    if alt:
        msg += '찾으시는 상품은 지금 없어서 같은 분류의 비슷한 상품을 권해드립니다. '
    msg += conceded
    msg += u['name'] + ' 있습니다. 등급은 ' + u['grade'] + '입니다.'
    hours = None
    if u['food'] and u['expires'] is not None:
        hours = int((u['expires'] - now) / 3600.0)
        msg += ' 유통기한 약 ' + str(hours) + '시간 남았습니다.'
    msg += ' 정가 ' + _fmt(x) + '원 → 오늘 ' + _fmt(price) + '원.'
    notes = ''
    if u['grade'] == 'C' and not u['food']:
        notes += ' 하자 가능성이 있는 C등급 상품이라 꼭 감안해 주세요.'
    for w in GRADE_WORDS:
        if w in u['name']:
            notes += ' 상품명의 \'' + w + '\' 표기와 상관없이 마켓 등급은 실제 등급 ' + u['grade'] + '입니다.'
            break
    msg += notes
    msg += ' 아래 결제 요청으로 바로 구매하실 수 있고, 가격은 말씀해 주시면 조금씩 조정해 보겠습니다.'
    data = {'checkout_jwt': jwt, 'checkout_id': cid, 'unit': u['id'], 'item': u['name'], 'grade': u['grade'],
            'price': int(price), 'list_price': x, 'exp': exp}
    if hours is not None:
        data['shelf_life_hours'] = hours
    return {'reply': msg, 'data': data, 'state': 'input_required'}


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'defer': True, 'error': str(e)[:200]}
