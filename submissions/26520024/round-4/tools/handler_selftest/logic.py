import json, re, base64, uuid, httpx
from email.utils import parsedate_to_datetime

DEFAULT = ['취나물 있어요?', '두부 있어요?', '콩나물', '김치 있어요?', '라면']
SUFFIX = ['있어요', '있나요', '있습니까', '있니', '주세요', '파나요', '팔아요', '있음', '요']
PART = ['은', '는', '이', '가', '을', '를', '도', '좀']
SKU_RE = re.compile(r'^G[0-9a-f]{8}$')

def load_prices():
    try:
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        return {'_error': 'prices.json: %s' % e}

def load_inventory(kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
    if r.status_code != 200:
        return {'_error': 'inventory HTTP %s: %s' % (r.status_code, r.text[:150])}
    return r.json()

def load_now(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/restock', timeout=10)
        if r.status_code == 200 and (r.json() or {}).get('now'):
            return float(r.json()['now'])
        d = r.headers.get('date')
        if d:
            return parsedate_to_datetime(d).timestamp()
    except Exception:
        pass
    return None

GRADE_RE = re.compile(r'([ABCabc])\s*등급')
STOP = {'하루', '이틀', '이상', '이하', '정도', '시간', '등급', '남은', '짜리'}

def keywords(text):
    out = []
    for w in re.split(r'[\s?!.,~]+', text or ''):
        for s in SUFFIX:
            if w.endswith(s) and len(w) > len(s):
                w = w[:-len(s)]
        if len(w) > 1 and w[-1] in PART:
            w = w[:-1]
        if not w or w in SUFFIX or w in STOP or GRADE_RE.fullmatch(w) or re.fullmatch(r'\d+(시간|일)?', w):
            continue
        out.append(w)
    return out

def candidates(tok):
    c = [tok]
    if len(tok) > 2:
        for x in (tok[-2:], tok[:2]):
            if x not in c and x not in STOP:
                c.append(x)
    return c

def local_match(msg, units):
    kws = keywords(msg)
    for tier in (0, 1):
        for k in kws:
            cs = [k] if tier == 0 else candidates(k)[1:]
            hits = [u for u in units if any(c in str(u.get('name') or '') or c in str(u.get('category') or '') for c in cs)]
            if hits:
                return kws, hits, k
    return kws, [], None

MATCHER = {'src': 'local'}

def match(msg, units):
    # Local copy of a2a_handler's matching rule; no other tool's code is run here.
    return local_match(msg, units)

def min_hours(msg):
    m = re.search(r'(\d+)\s*시간', msg or '')
    if m:
        return float(m.group(1))
    if '이틀' in (msg or ''):
        return 48.0
    if '하루' in (msg or ''):
        return 24.0
    return 0.0

def decode(jwt):
    p = jwt.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)).decode('utf-8'))

def offer(msg, units, by_sku, now, kit):
    kws, hits, tok = match(msg, units)
    gm = GRADE_RE.search(msg or '')
    want = gm.group(1).upper() if gm else None
    mh = max(1.0, min_hours(msg))
    live = []
    for u in hits:
        exp = u.get('expires_at')
        hl = None if exp is None else (float(exp) - now) / 3600.0
        if hl is not None and hl < mh:
            continue
        e = (by_sku.get(u.get('sku')) or {}).get(u.get('unit'))
        if not isinstance(e, dict) or e.get('ask') is None:
            continue
        live.append((u, e, hl))
    if not live:
        return {'msg': msg, 'flag': 'no_offer', 'keywords': kws}, None
    notice = None
    pool = live
    if want:
        same = [x for x in live if str(x[0].get('grade') or '').upper() == want]
        if same:
            pool = same
        else:
            notice = '%s %s등급은 지금 없습니다' % (tok or kws[0] if kws else '', want)
    u, e, hl = min(pool, key=lambda x: x[1]['ask'])
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(e['ask']), 'task': 'selftest-' + uuid.uuid4().hex[:10], 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u.get('grade'), 'warranty_hours': 0}
    jwt = kit.sign_jwt(payload, 'shop')
    d = decode(jwt)
    stock = {x.get('unit'): x for x in units}
    fl = e.get('floor')
    checks = {'item_sku': bool(SKU_RE.match(str(d.get('item')))), 'price_int': type(d.get('price')) is int, 'task_str': isinstance(d.get('task'), str), 'unit_in_stock': d.get('unit') in stock, 'claim_grade': d.get('claim') == (stock.get(d.get('unit')) or {}).get('grade'), 'price_ge_floor': isinstance(fl, (int, float)) and d.get('price', 0) >= fl, 'currency': d.get('currency') == 'credits'}
    line = '%s %s등급 %s원' % (str(u.get('name'))[:20], d['claim'], d['price'])
    reply = (notice + '. ' + line) if notice else line
    res = {'msg': msg, 'state': 'completed', 'sku': d['item'], 'unit': d['unit'], 'name': str(u.get('name'))[:20], 'grade': d['claim'], 'hours_left': None if hl is None else round(hl, 1), 'price': d['price'], 'fee_floor': fl, 'haggle_min': e.get('haggle_min'), 'reply': reply[:90], 'checks_failed': [k for k, v in checks.items() if not v]}
    if notice:
        res['notice'] = notice
    return res, {'payload': d, 'jwt': jwt, 'checks': checks}

def run(args, kit):
    try:
        msgs = (args or {}).get('messages') or DEFAULT
        prices = load_prices()
        if prices.get('_error'):
            return {'ok': False, 'error': prices['_error']}
        inv = load_inventory(kit)
        if not isinstance(inv, dict) or inv.get('_error'):
            return {'ok': False, 'error': (inv or {}).get('_error', 'bad inventory')}
        now = load_now(kit) or (float(inv['now']) if inv.get('now') else None)
        if now is None:
            return {'ok': False, 'error': 'no market time'}
        units = [u for u in (inv.get('units') or []) if isinstance(u, dict) and u.get('sku') and u.get('unit')]
        by_sku = prices.get('by_sku') or {}
        floors = prices.get('floors') or {}
        results, log = [], []
        for m in msgs:
            try:
                r, detail = offer(m, units, by_sku, now, kit)
            except Exception as e:
                r, detail = {'msg': m, 'flag': 'error', 'error': '%s: %s' % (type(e).__name__, e)}, None
            results.append(r)
            log.append({'result': r, 'detail': detail})
        null_floor = []
        for s in sorted(set(u['sku'] for u in units)):
            ent = by_sku.get(s) or {}
            if floors.get(s) is None or not ent or any(v.get('floor') is None for v in ent.values() if isinstance(v, dict)):
                null_floor.append(s)
        with open('offers_log.json', 'w', encoding='utf-8') as f:
            json.dump({'now': now, 'log': log, 'null_floor_skus': null_floor}, f, ensure_ascii=False, default=str)
        offers = sum(1 for r in results if r.get('state') == 'completed')
        bad = sum(1 for r in results if r.get('checks_failed'))
        return {'ok': True, 'now': now, 'matcher': MATCHER['src'], 'summary': '%d/%d offers, %d with failed checks, %d SKUs null floor' % (offers, len(results), bad, len(null_floor)), 'results': results, 'null_floor_skus': null_floor[:30], 'log': 'offers_log.json'}
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
