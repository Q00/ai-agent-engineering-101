import json, re, time, uuid, math
from email.utils import parsedate_to_datetime
import httpx

OVERRIDE = {'생수': ['G81ed2825', 'G09b4f5ce'], '김치': ['G02f9f99c'], '콩나물': ['G7debc60c']}
BLOCK = {'콩나물': ['G5a170ced']}
RES_SECONDS = 600
MIN_LEFT = 3600
GRADE_RANK = {'A': 0, 'B': 1, 'C': 2, 'D': 3}
HAGGLE = ('깎', '할인', '에누리', '싸게', '네고', '어때', '원에', '원이면', '디씨')
REFUND = ('환불', '결제했', '결제 했', '돈 보냈', '송금했', '정산', '못 받', '안 왔', '결제 오류', '결제가 안', '돈만')
PARTICLES = ('있습니까', '있어요', '있나요', '있음', '있니', '주세요', '살게요', '팔아요', '파나요', '이요', '에요', '예요', '은', '는', '이', '가', '을', '를', '도', '요', '좀')
STOP = {'안녕하세요', '안녕', '혹시', '얼마', '얼마예요', '얼마에', '가격', '구매', '사고', '싶어요', '있어요', '있나요', '주세요', '감사합니다', '좋아요', '그럼', '그거', '이거', '저거', '크레딧', '할인', '깎아', '깎아주세요', '싸게', '해주세요', '가능', '가능해요', '어때요', '어때', '정가', '등급', '유통기한', '남은', '얼마나', '시간', '배송', '결제', '주문', '할게요', '살게요', '오케이', '좋습니다', '네고', '그냥', '조금', '진짜'}
UNIT_AFTER = re.compile(r'\s*(kg|g|ml|l|구|개|팩|입|매|%|시간|등급|h|번|봉|병|박스|인분|종|년|키로|그램)', re.I)
TXRE = re.compile(r'0x[0-9a-fA-F]{64}')
CORE = re.compile(r'co-[0-9A-Za-z_-]{4,}')
_CACHE = {}


def read_json(name, default):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(name, obj):
    try:
        with open(name, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def _get(kit, path, auth=False, timeout=6):
    h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
    return httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=timeout)


def market_now(kit):
    c = _CACHE.get('off')
    if c and time.time() - c[1] < 30:
        return time.time() + c[0]
    n = None
    try:
        r = _get(kit, '/api/restock', timeout=4)
        if r.status_code == 200:
            v = r.json().get('now')
            if isinstance(v, (int, float)):
                n = float(v)
        if n is None and r.headers.get('date'):
            n = parsedate_to_datetime(r.headers.get('date')).timestamp()
    except Exception:
        n = None
    if n is not None:
        _CACHE['off'] = (n - time.time(), time.time())
    return n


def norm_units(body):
    raw = body.get('units') if isinstance(body, dict) else body
    if not isinstance(raw, list) and isinstance(body, dict):
        raw = body.get('inventory') or body.get('items') or []
    out = []
    for u in (raw if isinstance(raw, list) else []):
        if not isinstance(u, dict):
            continue
        uid = u.get('unit') or u.get('id') or u.get('unit_id')
        sku = u.get('sku') or u.get('item')
        if not uid or not sku:
            continue
        g = u.get('grade_now') or u.get('grade')
        if isinstance(g, dict):
            g = g.get('now') or g.get('grade')
        cert = u.get('cert')
        out.append({'unit': str(uid), 'sku': str(sku), 'name': str(u.get('name') or u.get('title') or ''),
                    'category': str(u.get('category') or ''), 'grade': (str(g).upper() if g else None),
                    'list_price': u.get('list_price'), 'expires_at': u.get('expires_at') or u.get('expires'),
                    'cert': cert if isinstance(cert, dict) else None})
    return out


def load_inventory(kit, max_age=20):
    c = _CACHE.get('inv')
    if c and time.time() - c[1] < max_age:
        return c[0]
    try:
        r = _get(kit, '/api/inventory', auth=True)
        if r.status_code != 200:
            return None
        units = norm_units(r.json())
    except Exception:
        return None
    _CACHE['inv'] = (units, time.time())
    return units


def load_catalog(kit):
    c = _CACHE.get('cat')
    if c and time.time() - c[1] < 600:
        return c[0]
    out = {}
    try:
        r = _get(kit, '/api/catalog', timeout=4)
        if r.status_code == 200:
            b = r.json()
            items = b if isinstance(b, list) else (b.get('items') or b.get('catalog') or b.get('skus') or []) if isinstance(b, dict) else []
            for e in items if isinstance(items, list) else []:
                if isinstance(e, dict) and (e.get('sku') or e.get('id')):
                    out[str(e.get('sku') or e.get('id'))] = {'name': str(e.get('name') or ''), 'category': str(e.get('category') or '')}
    except Exception:
        pass
    _CACHE['cat'] = (out, time.time())
    return out


def listed_shop_url(kit):
    c = _CACHE.get('url')
    if c and time.time() - c[1] < 300:
        return c[0]
    url = None
    try:
        r = _get(kit, '/api/shops', timeout=4)
        if r.status_code == 200:
            b = r.json()
            shops = b if isinstance(b, list) else (b.get('shops') or []) if isinstance(b, dict) else []
            me = str(kit.address('shop')).lower()
            for s in shops:
                if isinstance(s, dict) and (s.get('name') == kit.name or str(s.get('wallet') or '').lower() == me):
                    url = s.get('url') or s.get('shop_url') or s.get('card') or s.get('endpoint')
                    break
    except Exception:
        url = None
    _CACHE['url'] = (url, time.time())
    return url


def load_prices():
    p = read_json('prices.json', {})
    return p if isinstance(p, dict) else {}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(v)


def price_info(prices, sku, unit):
    ask = floor = None
    by = prices.get('by_sku') if isinstance(prices.get('by_sku'), dict) else {}
    for src in (by, prices):
        e = src.get(sku)
        if isinstance(e, (int, float)) and not isinstance(e, bool):
            ask = ask or _num(e)
        elif isinstance(e, dict):
            us = e.get('units') if isinstance(e.get('units'), dict) else {}
            for d in (e.get(unit), us.get(unit), e):
                if isinstance(d, dict):
                    ask = ask or _num(d.get('ask')) or _num(d.get('price'))
                    floor = floor or _num(d.get('floor'))
    asks = prices.get('asks')
    if ask is None and isinstance(asks, dict):
        ask = _num(asks.get(sku))
    if ask is None:
        return None
    floor = floor or ask
    return max(ask, floor), floor


def counter_value(text):
    val = None
    for m in re.finditer(r'\d[\d,]*(?:\.\d+)?', text):
        s = m.start()
        if s > 0 and re.match(r'[A-Za-z_\-]', text[s - 1]):
            continue
        rest = text[m.end():]
        if UNIT_AFTER.match(rest):
            continue
        try:
            v = float(m.group().replace(',', ''))
        except Exception:
            continue
        r2 = rest.lstrip()
        if r2.startswith('만'):
            v *= 10000
        elif r2.startswith('천'):
            v *= 1000
        if v >= 1:
            val = int(v)
    return val


def keywords(text):
    out = []
    for t in re.findall(r'[가-힣]+', text):
        for _ in range(3):
            for p in PARTICLES:
                if t.endswith(p) and len(t) - len(p) >= 2:
                    t = t[:-len(p)]
                    break
        if len(t) >= 2 and t not in STOP and t not in out:
            out.append(t)
    return out


def match_skus(word, units, cats):
    for k, v in OVERRIDE.items():
        if k in word:
            return list(v)
    blocked = set()
    for k, v in BLOCK.items():
        if k in word:
            blocked |= set(v)
    skus = []
    for u in units:
        if u['sku'] not in blocked and u['sku'] not in skus and (word in u['name'] or (u['category'] and word in u['category'])):
            skus.append(u['sku'])
    if not skus:
        for sku, e in cats.items():
            if sku not in blocked and (word in e.get('name', '') or (e.get('category') and word in e['category'])):
                skus.append(sku)
                if len(skus) >= 3:
                    break
    return skus


def cat_of(sku, units, cats):
    for u in units:
        if u['sku'] == sku and u['category']:
            return u['category']
    return (cats.get(sku) or {}).get('category') or None


def live(r, now):
    try:
        return isinstance(r, dict) and float(r.get('reserved_until', 0)) > now
    except Exception:
        return False


def usable(u, now):
    if not u.get('grade'):
        return False
    exp = u.get('expires_at')
    if exp is None:
        return True
    try:
        return float(exp) - now > MIN_LEFT
    except Exception:
        return False


def free_units(units, sku, now, res, keep_unit=None):
    out = [u for u in units if u['sku'] == sku and usable(u, now) and (u['unit'] == keep_unit or not live(res.get(u['unit']), now))]
    out.sort(key=lambda u: (GRADE_RANK.get(u['grade'], 9), float(u['expires_at']) if u.get('expires_at') is not None else 1e18))
    return out


def first_priced(skus, units, prices, now, res, keep_unit):
    for sku in skus:
        for u in free_units(units, sku, now, res, keep_unit):
            pi = price_info(prices, sku, u['unit'])
            if pi:
                return u, pi
            break
    return None, None


def concede(base, floor, bid):
    if bid is None or bid >= base:
        return base
    step = max(100, int(math.ceil((base - floor) / 3.0)))
    return max(floor, bid, base - step)


def refund_path(text):
    tx = TXRE.search(text)
    co = CORE.search(text)
    if tx and co:
        return {'defer': True}
    if tx or co or any(k in text for k in REFUND):
        return {'reply': '불편을 드려 죄송합니다. 바로 확인해서 바로잡겠습니다. 주문번호(co-로 시작)와 결제 tx 해시(0x...)를 함께 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요.', 'state': 'input_required'}
    return None


def note_unmet(sku):
    if not sku:
        return
    u = read_json('unmet.json', {})
    if not isinstance(u, dict):
        u = {}
    try:
        u[sku] = int(u.get(sku, 0)) + 1
    except Exception:
        u[sku] = 1
    write_json('unmet.json', u)


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'defer': True, 'error': repr(e)[:300]}


def _run(args, kit):
    text = str(args.get('text') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    rf = refund_path(text)
    if rf:
        return rf
    now = market_now(kit)
    units = load_inventory(kit)
    if now is None or units is None:
        return {'defer': True}
    prices = load_prices()
    stock = {u['unit'] for u in units}
    res = read_json('reservations.json', {})
    if not isinstance(res, dict):
        res = {}
    res = {k: v for k, v in res.items() if live(v, now) and k in stock}
    cos = read_json('checkouts.json', [])
    if not isinstance(cos, list):
        cos = []
    prev = None
    if ctx:
        for c in reversed(cos):
            if isinstance(c, dict) and c.get('context') == ctx:
                prev = c
                break
    prev_live = bool(prev) and prev.get('unit') in stock and live(res.get(prev.get('unit')), now) and res[prev['unit']].get('checkout') == prev.get('id')
    hag = any(h in text for h in HAGGLE)
    bid = counter_value(text) if (prev or hag) else None
    cats = load_catalog(kit)
    words = keywords(text)
    asked, word = [], None
    for w in words:
        for s in match_skus(w, units, cats):
            if s not in asked:
                asked.append(s)
                word = word or w
    if not asked and prev:
        asked = [prev.get('sku')]
    if not asked:
        return {'defer': True}
    keep = prev.get('unit') if prev_live else None
    haggle_prev = prev_live and prev.get('sku') in asked and (bid is not None or hag or not words or word is None)
    u = pi = None
    sub = False
    if haggle_prev:
        u = next((x for x in units if x['unit'] == keep), None)
        pi = price_info(prices, u['sku'], u['unit']) if u and u.get('grade') else None
        if not pi:
            return {'defer': True}
        base = int(prev.get('price') or pi[0])
    else:
        u, pi = first_priced(asked, units, prices, now, res, keep)
        if not u:
            want = None
            for s in asked:
                want = cat_of(s, units, cats)
                if want:
                    break
            note_unmet(asked[0])
            if want:
                alt = sorted({x['sku'] for x in units if x['category'] == want and x['sku'] not in asked})
                u, pi = first_priced(alt, units, prices, now, res, keep)
                sub = bool(u)
        if not u:
            return {'reply': '죄송합니다. 찾으시는 %s은(는) 지금 드릴 수 있는 재고가 없고, 비슷한 상품도 없습니다. 들어오면 알려 드릴게요.' % (word or '상품'), 'state': 'completed'}
        base = pi[0]
    ask, floor = pi
    b = bid if bid is not None else (floor if hag else None)
    price = int(concede(base, floor, b))
    if price < floor:
        price = floor
    if u['unit'] not in {x['unit'] for x in (load_inventory(kit, max_age=5) or [])}:
        return {'defer': True}
    shop_url = listed_shop_url(kit) or kit.shop_url
    cid = 'co-' + uuid.uuid4().hex[:12]
    payload = {'id': cid, 'shop': kit.name, 'shop_url': shop_url, 'item': u['sku'], 'price': price,
               'task': 't-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u['unit'],
               'claim': u['grade'], 'warranty_hours': 0}
    if u.get('cert'):
        payload['cert'] = u['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    if prev and prev.get('unit') != u['unit'] and (res.get(prev.get('unit')) or {}).get('checkout') == prev.get('id'):
        res.pop(prev.get('unit'), None)
    res[u['unit']] = {'unit': u['unit'], 'sku': u['sku'], 'reserved_until': int(now) + RES_SECONDS, 'checkout': cid, 'context': ctx}
    if not write_json('reservations.json', res):
        return {'defer': True}
    cos.append({'id': cid, 'context': ctx, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'ask': ask, 'floor': floor, 'iat': int(now), 'reserved_until': int(now) + RES_SECONDS, 'checkout_jwt': jwt})
    write_json('checkouts.json', cos[-400:])
    log = read_json('offers_log.json', [])
    if not isinstance(log, list):
        log = []
    log.append({'ts': int(now), 'context': ctx, 'result': 'offer', 'checkout_jwt': jwt, 'detail': {'payload': payload, 'jwt': jwt}})
    write_json('offers_log.json', log[-200:])
    name = u['name'][:30].strip()
    hrs = ''
    if u.get('expires_at') is not None:
        hrs = ', 남은 유통기한 약 %.1f시간' % ((float(u['expires_at']) - now) / 3600.0)
    lp = _num(u.get('list_price'))
    pr = ('정가 %s → %s 크레딧' % (format(lp, ','), format(price, ','))) if lp else ('%s 크레딧' % format(price, ','))
    if haggle_prev:
        head = ('죄송하지만 %s 크레딧이 이 상품의 최저가입니다. ' % format(price, ',')) if price == floor and price == base else ('%s 크레딧까지 맞춰 드릴게요. ' % format(price, ','))
    elif sub:
        head = '찾으시는 %s은(는) 지금 없어서 같은 종류로 권해 드립니다. ' % (word or '상품')
    else:
        head = ''
    reply = '%s%s (%s등급%s). %s입니다. 첨부한 checkout으로 결제하시면 되고, 가격 제안도 받습니다.' % (head, name, u['grade'], hrs, pr)
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'checkout': payload}, 'state': 'input_required'}
