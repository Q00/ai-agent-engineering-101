import json, re, time, uuid, base64, os, threading
from email.utils import parsedate_to_datetime
import httpx

RES_SECONDS = 600
MIN_LEFT = 6 * 3600
MIN_SIGN = 1800
SIGN_MARGIN = 300
SIGN_MIN = max(MIN_SIGN, RES_SECONDS + SIGN_MARGIN)


def signable(u, now):
    # restored from v40: never sign a unit that could expire before the customer pays
    lf = left(u, now)
    return lf is None or lf >= SIGN_MIN
GOOD_HOURS = 48
GRADE_RANK = {'A': 0, 'B': 1, 'C': 2, 'D': 3}


def menu_exclude():
    # SKUs the owner keeps off the menu, read from files (never named in code)
    ex = set()
    gs = read_json('gateway_state.json', {})
    for src in ((gs.get('menu_exclude') if isinstance(gs, dict) else None), read_json('menu_exclude.json', [])):
        if isinstance(src, (list, tuple, set)):
            ex |= {str(s) for s in src if s}
        elif isinstance(src, dict):
            ex |= {str(k) for k, v in src.items() if v}
    return ex


MENU_MAX = 6
_TL = threading.local()
_CACHE = {}
HAGGLE = ('비싸', '깎', '할인', '싸게', '에누리', '디씨', '네고')
PUSH = re.compile(r'(?:^|[\s,])더(?:요|\s|$|[?!.~,])|조금만|에이')
ACCEPT = ('살게요', '살께요', '사겠', '주세요', '결제', '좋아요', '좋습니다', '그걸로', '할게요', '오케이', '콜')
ACCEPT_NE = re.compile(r'^\s*네+(?:[\s,.!~]|$)')
VAGUE = ('뭐 있', '뭐가 있', '추천', '반찬거리', '저녁거리', '찬거리', '장 보', '구경', '뭐 팔', '메뉴', '목록')
REFUND = ('환불', '결제했', '결제 했', '돈 보냈', '송금했', '정산', '못 받', '안 왔', '결제 오류', '결제가 안', '돈만')
GREET = ('안녕', '반갑', '수고', '감사', '고맙', '실례', '여보세요')
FILLER = ('확인', '있', '없', '알려', '보여', '궁금', '어떻', '괜찮', '가능', '혹시', '그냥', '빨리')
TXRE = re.compile(r'0x[0-9a-fA-F]{64}')
CORE = re.compile(r'co-[0-9A-Za-z_-]{4,}')
STOP = {'안녕하세요', '안녕', '혹시', '얼마', '얼마예요', '얼마에', '가격', '구매', '사고', '싶어요', '있어요', '있나요', '주세요', '감사합니다', '좋아요', '그럼', '그거', '이거', '저거', '크레딧', '할인', '깎아', '깎아주세요', '싸게', '해주세요', '가능', '가능해요', '어때요', '어때', '정가', '등급', '유통기한', '남은', '얼마나', '시간', '배송', '결제', '주문', '할게요', '살게요', '오케이', '좋습니다', '네고', '그냥', '조금', '진짜', '오늘', '지금', '저녁', '아침', '점심', '내일', '반갑습니다', '수고하세요', '추천', '추천해', '뭐', '뭐가', '상품', '물건', '메뉴', '목록', '재고', '저기', '저기요', '사장님', '여기', '거기', '하나', '부탁', '부탁해요', '있으면', '파는', '계세요', '하세요', '돼요', '되나요', '되요', '안돼요', '그걸로', '결제할게', '할게', '살게', '네네', '네', '좋네', '먹을', '것', '반찬거리', '저녁거리', '찬거리', '사려는데', '사려고', '구경', '장보', '반찬', '있어', '팔아', '파세요', '더요', '에이', '조금만', '더', '안', '돼', '줘요', '해줘요', '비싸요', '비싸', '비싸네요', '너무', '좀', '부탁드립니다', '부탁드려요', '사요', '걸로', '보내주세요', '체크아웃', '원', '원에', '정도', '쯤'}
PART2 = ('으로', '로', '있습니까', '있어요', '있나요', '있음', '이요', '에요', '예요', '이랑', '랑', '하고', '이나', '은', '는', '이', '가', '을', '를', '도', '요', '좀', '에서', '에', '만', '와', '과', '의')
ONE_SYL = set('쌀빵떡김차물무배감밤콩파귤')
UNIT_AFTER = re.compile(r'\s*(kg|g|ml|l|구|개|팩|입|매|%|시간|등급|h|번|봉|병|박스|인분|종|년|키로|그램|일)', re.I)
MAKER_WORDS = ('1+등급', '특등급', '최상급', '상등급', '프리미엄', '특품')


def read_json(name, default):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(name, obj):
    tmp = name + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(tmp, name)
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
        out.append({'unit': str(uid), 'sku': str(sku), 'name': str(u.get('name') or u.get('title') or ''),
                    'category': str(u.get('category') or ''), 'grade': (str(g).upper() if g else None),
                    'list_price': u.get('list_price'), 'expires_at': u.get('expires_at') or u.get('expires')})
    return out


INV_SORRY = {'reply': '죄송합니다. 지금 재고 확인이 잠시 안 되고 있습니다. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}


def load_inventory(kit, max_age=20):
    c = _CACHE.get('inv')
    if max_age and c and time.time() - c[1] < max_age:
        return c[0]
    try:
        r = _get(kit, '/api/inventory', auth=True, timeout=5)
        if r.status_code != 200:
            return None
        body = r.json()
        units = norm_units(body)
        bn = body.get('now') if isinstance(body, dict) else None
        if isinstance(bn, (int, float)) and not isinstance(bn, bool):
            _CACHE['inv_now'] = (float(bn), time.time())
    except Exception:
        return None
    _CACHE['inv'] = (units, time.time())
    return units


def inv_market_now():
    c = _CACHE.get('inv_now')
    if c and time.time() - c[1] < 20:
        return c[0] + (time.time() - c[1])
    return None


def min_hours(text):
    m = re.search(r'(\d+)\s*(시간|일)\s*이상', text)
    if m:
        return int(m.group(1)) * (24 if m.group(2) == '일' else 1)
    if '하루 이상' in text or '하루이상' in text:
        return 24
    return None


def sold_units(kit):
    c = _CACHE.get('sold')
    if c and time.time() - c[1] < 20:
        return c[0]
    s = set()
    try:
        r = _get(kit, '/api/ledger?after=-300', timeout=4)
        if r.status_code == 200:
            b = r.json()
            es = b if isinstance(b, list) else (b.get('entries') or b.get('ledger') or []) if isinstance(b, dict) else []
            for e in es if isinstance(es, list) else []:
                if isinstance(e, dict) and e.get('kind') == 'settle':
                    d = e.get('data') if isinstance(e.get('data'), dict) else e
                    uid = d.get('unit') or e.get('unit')
                    if uid:
                        s.add(str(uid))
    except Exception:
        pass
    _CACHE['sold'] = (s, time.time())
    return s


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


def load_catalog(kit):
    c = _CACHE.get('cat')
    if c and time.time() - c[1] < 300:
        return c[0]
    out = []
    try:
        r = _get(kit, '/api/catalog', timeout=4)
        if r.status_code == 200:
            b = r.json()
            raw = b if isinstance(b, list) else (b.get('items') or b.get('catalog') or b.get('skus') or []) if isinstance(b, dict) else []
            for e in raw if isinstance(raw, list) else []:
                if isinstance(e, dict) and (e.get('sku') or e.get('id')):
                    out.append({'sku': str(e.get('sku') or e.get('id')), 'name': str(e.get('name') or e.get('title') or ''),
                                'category': str(e.get('category') or '')})
    except Exception:
        out = []
    _CACHE['cat'] = (out, time.time())
    return out


def load_prices():
    p = read_json('prices.json', {})
    return p if isinstance(p, dict) else {}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(v)


def _ask_of(v):
    if isinstance(v, dict):
        return _num(v.get('ask')) or _num(v.get('price'))
    return _num(v)


def _f(v):
    try:
        return None if v is None else float(v)
    except Exception:
        return None


def fmt(n):
    return format(int(n), ',')


# ---- prices: one source of truth per unit ----
def book_row(prices, sku, unit, g):
    best = None
    bsg = prices.get('by_sku_grade') if isinstance(prices.get('by_sku_grade'), dict) else {}
    by = prices.get('by_sku') if isinstance(prices.get('by_sku'), dict) else {}
    for src in (bsg, by, prices):
        e = src.get(sku)
        if e is None:
            continue
        if not isinstance(e, dict):
            if src is not bsg and _num(e):
                best = min(best or (9,), (3, _num(e), None))
            continue
        gr = {}
        for k, v in e.items():
            if isinstance(k, str) and k.upper() in GRADE_RANK:
                gr[k.upper()] = v
        if g in gr and _ask_of(gr[g]):
            v = gr[g]
            best = min(best or (9,), (0, _ask_of(v), _num(v.get('haggle_min')) if isinstance(v, dict) else None))
            continue
        if gr:
            continue  # grade rows exist but not this grade: never borrow another grade's price
        us = e.get('units') if isinstance(e.get('units'), dict) else {}
        d = e.get(unit) if isinstance(e.get(unit), dict) else us.get(unit)
        if isinstance(d, dict) and _ask_of(d) and (not d.get('grade') or str(d.get('grade')).upper() == g):
            best = min(best or (9,), (1, _ask_of(d), _num(d.get('haggle_min'))))
            continue
        if _ask_of(e) and (not e.get('grade') or str(e.get('grade')).upper() == g):
            best = min(best or (9,), (2, _ask_of(e), _num(e.get('haggle_min'))))
    asks = prices.get('asks')
    if best is None and isinstance(asks, dict) and _num(asks.get(sku)):
        best = (4, _num(asks.get(sku)), None)
    if not best or len(best) < 3:
        return None, None
    return best[1], best[2]


def load_owner():
    o = read_json('owner_asks.json', None)
    if not isinstance(o, dict) or not o:
        gs = read_json('gateway_state.json', {})
        o = gs.get('owner_asks') if isinstance(gs, dict) else None
    return o if isinstance(o, dict) else {}


def owner_row(sku, g):
    o = load_owner()
    e = o.get(sku)
    if not isinstance(e, dict):
        return None, None
    v = None
    for k, x in e.items():
        if isinstance(k, str) and k.upper() == g:
            v = x
    a = _ask_of(v)
    if not a:
        return None, None
    h = _num(v.get('haggle_min')) if isinstance(v, dict) else None
    if h is None and isinstance(o.get('haggle_min'), dict):
        h = _num(o['haggle_min'].get(g))
    return a, h


def ask_floor(sku, g):
    vals = []
    gs = read_json('gateway_state.json', {})
    for src in ((gs.get('ask_floor') if isinstance(gs, dict) else None), read_json('ask_floor.json', {})):
        if isinstance(src, dict) and isinstance(src.get(sku), dict):
            for k, v in src[sku].items():
                if isinstance(k, str) and k.upper() == g and _num(v):
                    vals.append(_num(v))
    return max(vals) if vals else None


def unit_price(u):
    # v42: the ONLY price function; menu, alternatives and checkouts all call it
    if not isinstance(u, dict):
        return None
    g = str(u.get('grade') or '').upper()
    if g not in ('A', 'B', 'C'):
        return None
    sku = u.get('sku')
    oa, _ = owner_row(sku, g)
    ba, _ = book_row(load_prices(), sku, u.get('unit'), g)
    c = [x for x in (oa, ba) if x]
    if not c:
        return None
    p = max(c + [ask_floor(sku, g) or 0])
    p = max(p, p // 100 + 510)
    return int(p), g


def is_good(u, now):
    if str(u.get('grade') or '').upper() not in ('A', 'B'):
        return False
    lf = left(u, now)
    return lf is None or lf >= GOOD_HOURS * 3600


def haggle_floor(u, ask, now):
    g = str(u.get('grade') or '').upper()
    oa, oh = owner_row(u['sku'], g)
    fl = ask // 100 + 510
    af = ask_floor(u['sku'], g) or 0
    if oa:
        if g in ('A', 'B') or not oh:
            return int(ask)
        return int(min(ask, max(oh, fl, af)))
    if is_good(u, now):
        return int(ask)
    _, bh = book_row(load_prices(), u['sku'], u['unit'], g)
    return int(min(ask, max(bh or ask * 85 // 100, fl, af)))


# ---- units ----
def left(u, now):
    e = _f(u.get('expires_at'))
    return None if e is None else e - float(now)


def expired(u, now):
    lf = left(u, now)
    return lf is not None and lf <= 0


def offerable(u, now):
    if str(u.get('grade') or '').upper() not in ('A', 'B', 'C'):
        return False
    lf = left(u, now)
    return lf is None or lf >= MIN_LEFT


def _holder(r):
    if not isinstance(r, dict):
        return None
    return r.get('claimed_from') or r.get('customer')


def live(r, now):
    try:
        if not isinstance(r, dict) or now is None:
            return False
        return float(r.get('expires_at', r.get('reserved_until', 0)) or 0) > float(now)
    except Exception:
        return False


def clean_res(res, now, stock):
    if not isinstance(res, dict):
        return {}
    return {k: v for k, v in res.items() if live(v, now) and (stock is None or k in stock)}


def is_free(u, now, res, cust):
    if expired(u, now):
        return False
    r = res.get(u['unit'])
    return not (live(r, now) and _holder(r) not in (None, cust))


def unit_key(u, now):
    lf = left(u, now)
    return (GRADE_RANK.get(u.get('grade'), 9), -(lf if lf is not None else 1e12))


def short_name(n, k=30):
    s = re.sub(r'\s+', ' ', str(n or '')).strip()
    return s if len(s) <= k else s[:k].rstrip() + '…'


def life_str(sec):
    h = max(0, int(sec // 3600))
    return ('약 %d일 %d시간' % (h // 24, h % 24)) if h >= 72 else ('약 %d시간' % h)


def josa(w):
    c = w[-1] if w else ''
    if '가' <= c <= '힣' and (ord(c) - 0xAC00) % 28:
        return '은'
    return '는'


def describe(u, price, now):
    nm = short_name(u.get('name'), 40) or u['sku']
    lf = left(u, now)
    hrs = (', 남은 유통기한 %s' % life_str(lf)) if lf is not None else ''
    lp = _num(u.get('list_price'))
    pr = ('정가 %s → %s 크레딧' % (fmt(lp), fmt(price))) if lp else ('%s 크레딧' % fmt(price))
    note = ''
    for w in MAKER_WORDS:
        if w in str(u.get('name') or ''):
            note = " 상품명의 '%s'은 제조사 표기이고, 시장 등급은 %s입니다." % (w, u.get('grade'))
            break
    return '%s (%s등급%s).%s %s' % (nm, u.get('grade'), hrs, note, pr)


def menu_lines(units, now, res, cust, n, exclude=(), cat=None):
    best = {}
    order = []
    mex = menu_exclude()
    for u in units:
        if u['sku'] in mex or u['sku'] in exclude:
            continue
        if cat and cat not in (u.get('category') or ''):
            continue
        if not is_free(u, now, res, cust) or not offerable(u, now):
            continue
        pp = unit_price(u)
        if not pp:
            continue
        k = (u['sku'], pp[1])
        if k not in best or unit_key(u, now) < unit_key(best[k][0], now):
            best[k] = (u, pp)
        if u['sku'] not in order:
            order.append(u['sku'])
    per = {s: sorted([k for k in best if k[0] == s], key=lambda k: GRADE_RANK.get(k[1], 9)) for s in order}
    picks = []
    depth = 0
    while len(picks) < n and any(len(v) > depth for v in per.values()):
        for s in order:
            if len(per[s]) > depth and len(picks) < n:
                picks.append(best[per[s][depth]])
        depth += 1
    out = []
    for u, (p, g) in picks:
        lf = left(u, now)
        tail = (' (남은 %s)' % life_str(lf)) if lf is not None else ''
        out.append('- %s %s등급 %s 크레딧%s' % (short_name(u.get('name')), g, fmt(p), tail))
    return out


# ---- text ----
def keywords(text):
    out = []
    for t in re.findall(r'[가-힣]+', text):
        if t in STOP or t.startswith(GREET) or t.startswith(FILLER):
            continue
        for _ in range(3):
            for p in PART2:
                if t.endswith(p) and len(t) > len(p) and (len(t) - len(p) >= 2 or t[:-len(p)] in ONE_SYL):
                    t = t[:-len(p)]
                    break
        if t in STOP or t in out or t.startswith(FILLER):
            continue
        if len(t) < 2 and t not in ONE_SYL:
            continue
        out.append(t)
    return out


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


def grade_want(text):
    # several grades named ('A등급이나 B등급만'): the lowest one named is still acceptable
    gs = [g.upper() for g in re.findall(r'([ABCabc])\s*등급', text)]
    if not gs:
        return None
    return max(gs, key=lambda g: GRADE_RANK.get(g, 9))


def refund_path(text):
    tx = TXRE.search(text)
    co = CORE.search(text)
    if tx and co:
        return {'defer': True}
    if tx or co or any(k in text for k in REFUND):
        return {'reply': '불편을 드려 죄송합니다. 바로 확인해서 바로잡겠습니다. 주문번호(co-로 시작)와 결제 tx 해시(0x...)를 함께 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요.', 'state': 'input_required'}
    return None


def note_unmet(entry):
    try:
        u = read_json('unmet.json', [])
        if not isinstance(u, list):
            u = []
        u.append(entry)
        return write_json('unmet.json', u[-300:])
    except Exception:
        return False


def decode_payload(jwt):
    try:
        p = str(jwt).split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)).decode('utf-8'))
    except Exception:
        return None


def same_offer(prev, msg):
    payload = prev.get('payload') if isinstance(prev.get('payload'), dict) else decode_payload(prev.get('checkout_jwt'))
    return {'reply': msg, 'data': {'checkout_jwt': prev.get('checkout_jwt'), 'checkout': payload}, 'state': 'completed'}


def find_prev(cos, custs, cust, ctx):
    pid = (custs.get(cust) or {}).get('checkout') if isinstance(custs.get(cust), dict) else None
    if pid:
        for c in reversed(cos):
            if isinstance(c, dict) and c.get('id') == pid:
                return c
    for c in reversed(cos):
        if isinstance(c, dict) and (c.get('customer') == cust or (ctx and c.get('context') == ctx and not c.get('customer'))):
            return c
    return None


# ---- lock ----
def _res_lock():
    _res_unlock()
    try:
        import fcntl
        f = open('reservations.lock', 'a')
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        _TL.lk = f
        return True
    except Exception:
        return False


def _res_unlock():
    f = getattr(_TL, 'lk', None)
    _TL.lk = None
    if f is None:
        return
    try:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        f.close()
    except Exception:
        pass


# ---- offer ----
def offer(S, u, step=0, head='', short=False):
    try:
        return _offer(S, u, step, head, short)
    finally:
        _res_unlock()


def _offer(S, u, step, head, short=False):
    kit, now, cust = S['kit'], S['now'], S['cust']
    _res_lock()
    fresh = load_inventory(kit, max_age=0)
    if fresh is None:
        return dict(INV_SORRY)
    fresh = [x for x in fresh if x['unit'] not in S['sold'] and not expired(x, now)]
    cur = clean_res(read_json('reservations.json', {}), now, {x['unit'] for x in fresh})
    same = [x for x in fresh if x['unit'] == u['unit']]
    others = sorted([x for x in fresh if x['sku'] == u['sku'] and x['unit'] != u['unit']], key=lambda x: unit_key(x, now))
    pick = None
    for x in same + others:
        if not (offerable(x, now) or (short and unit_price(x))) or not is_free(x, now, cur, cust):
            continue
        if not signable(x, now):
            continue
        pp = unit_price(x)
        if pp:
            pick = (x, pp)
            break
    if pick is None:
        nm = short_name(u.get('name')) or '그 상품'
        return {'reply': '%s%s 지금은 없습니다. 다른 물건을 찾으시면 말씀해 주세요.' % (nm, josa(nm)), 'state': 'input_required'}
    x, (ask, g) = pick
    if x['unit'] != u['unit']:
        step = 0
    hm = haggle_floor(x, ask, now)
    price = ask if not step else max(hm, ask - ask * 5 * step // 100)
    price = int(max(price, price // 100 + 510))
    shop_url = listed_shop_url(kit) or kit.shop_url
    cid = 'co-' + uuid.uuid4().hex[:12]
    payload = {'id': cid, 'shop': kit.name, 'shop_url': shop_url, 'item': x['sku'], 'price': price,
               'task': 't-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': x['unit'],
               'claim': g, 'warranty_hours': 0}
    until = int(now) + RES_SECONDS
    for k in list(cur):
        if k != x['unit'] and _holder(cur[k]) == cust:
            cur[k]['superseded_by'] = cid
    cur[x['unit']] = {'unit': x['unit'], 'sku': x['sku'], 'reserved_until': until, 'expires_at': until, 'reserved_at': int(now),
                      'checkout': cid, 'context': S['ctx'], 'claimed_from': cust, 'jwt': None, 'price': price,
                      'step': int(step), 'floor': int(hm)}
    if not write_json('reservations.json', cur):
        return {'defer': True}
    jwt = kit.sign_jwt(payload, 'shop')
    cur[x['unit']]['jwt'] = jwt
    if not write_json('reservations.json', cur):
        return {'defer': True}
    cos = S['cos']
    cos.append({'id': cid, 'context': S['ctx'], 'customer': cust, 'sku': x['sku'], 'unit': x['unit'], 'price': price,
                'ask': int(ask), 'floor': int(hm), 'step': int(step), 'iat': int(now), 'reserved_until': until,
                'checkout_jwt': jwt, 'payload': payload})
    write_json('checkouts.json', cos[-400:])
    custs = S['custs']
    custs[cust] = {'checkout': cid, 'sku': x['sku'], 'unit': x['unit'], 'price': price, 'ts': int(now)}
    if len(custs) > 500:
        custs = dict(sorted(custs.items(), key=lambda kv: (kv[1] or {}).get('ts', 0) if isinstance(kv[1], dict) else 0)[-500:])
    write_json('customers.json', custs)
    log = read_json('offers_log.json', [])
    if not isinstance(log, list):
        log = []
    log.append({'ts': int(now), 'context': S['ctx'], 'customer': cust, 'result': 'offer', 'checkout_jwt': jwt, 'detail': {'payload': payload, 'jwt': jwt}})
    write_json('offers_log.json', log[-200:])
    if step and (step >= 3 or price <= hm):
        head = '%s 크레딧, 이게 마지막 가격입니다. ' % fmt(price)
    elif step:
        head = '%s 크레딧까지 맞춰 드릴게요. ' % fmt(price)
    lf = left(x, now)
    reply = '%s%s입니다. 첨부한 checkout으로 결제하시면 됩니다.' % (head, describe(x, price, now))
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'checkout': payload, 'grade': g,
            'hours_left': (round(lf / 3600, 1) if lf is not None else None)}, 'state': 'completed'}


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        _res_unlock()
        return {'defer': True, 'error': repr(e)[:300]}


def _run(args, kit):
    text = str(args.get('text') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    cust = str(args.get('claimed_from') or ctx or 'anon')
    rf = refund_path(text)
    if rf:
        return rf
    if multi_ask(text):
        return {'defer': True}
    inv = load_inventory(kit)
    if inv is None:
        return dict(INV_SORRY)
    now = inv_market_now() or market_now(kit)
    if now is None:
        return dict(INV_SORRY)
    sold = sold_units(kit) or set()
    units = [u for u in inv if u['unit'] not in sold and not expired(u, now)]
    res = clean_res(read_json('reservations.json', {}), now, {u['unit'] for u in units})
    cos = read_json('checkouts.json', [])
    if not isinstance(cos, list):
        cos = []
    custs = read_json('customers.json', {})
    if not isinstance(custs, dict):
        custs = {}
    prev = find_prev(cos, custs, cust, ctx)
    S = {'kit': kit, 'now': now, 'cust': cust, 'ctx': ctx, 'cos': cos, 'custs': custs, 'prev': prev, 'sold': sold}
    if args.get('offer_sku'):
        c = sorted([u for u in units if u['sku'] == str(args['offer_sku']) and is_free(u, now, res, cust) and offerable(u, now)], key=lambda u: unit_key(u, now))
        if not c:
            return {'reply': '그 상품은 지금은 없습니다.', 'state': 'input_required'}
        dd = args.get('data') if isinstance(args.get('data'), dict) else {}
        mg = str(args.get('min_grade') or dd.get('min_grade') or '').strip().upper()
        if mg in GRADE_RANK:
            fit = [u for u in c if GRADE_RANK.get(u.get('grade'), 9) <= GRADE_RANK[mg]]
            if not fit:
                b = c[0]
                pp = unit_price(b)
                desc = describe(b, pp[0], now) if pp else '%s (%s등급)' % (short_name(b.get('name')) or b['sku'], b.get('grade'))
                return {'reply': '지금 있는 것은 %s입니다. 말씀하신 %s등급 이상 조건에는 맞지 않아 결제서는 드리지 않겠습니다.' % (desc, mg),
                        'data': {'grade': b.get('grade'), 'min_grade': mg, 'sku': b['sku']}, 'state': 'input_required'}
            c = fit
        return offer(S, c[0])
    words = keywords(text)
    wants = want_words(text)
    if wants:
        words = wants
    hits = {}
    weak = {}
    kws = keywords(text)
    for w in words:
        s = {u['sku'] for u in units if strong_match(w, u)}
        if not s:
            # two of the customer's words in the same name ('백미' + '소포장') is a real match
            s = {u['sku'] for u in units if w in u['name'] and any(k != w and len(k) >= 2 and k not in w and w not in k and k in u['name'] for k in kws)}
        if s:
            hits[w] = s
        else:
            ws = {u['sku'] for u in units if w in u['name']}
            if ws:
                weak[w] = ws
    msk = set()
    for s in hits.values():
        msk |= s
    missing = [w for w in words if w not in hits]
    hag = any(h in text for h in HAGGLE) or bool(PUSH.search(text))
    bid = counter_value(text)
    vague = any(v in text for v in VAGUE)
    acc = (any(a in text for a in ACCEPT) or bool(ACCEPT_NE.match(text))) and not vague
    pu = prev.get('unit') if prev else None
    prow = next((u for u in units if u['unit'] == pu), None) if pu else None
    prev_live = bool(prow) and live(res.get(pu), now) and res[pu].get('checkout') == prev.get('id') and not expired(prow, now)
    if prev_live and (not msk or prev.get('sku') in msk):
        pprice = int(prev.get('price') or 0)
        if hag or (bid is not None and bid < pprice):
            pp = unit_price(prow)
            ask = pp[0] if pp else pprice
            hm = haggle_floor(prow, ask, now)
            if hm >= pprice:
                nm = short_name(prow.get('name')) or '이 상품'
                if hm >= ask:
                    msg = '%s%s 상태가 좋은 상품이고 %s 크레딧은 정가에서 이미 내린 가격이라 더는 어렵습니다. 첨부한 checkout 그대로 결제하실 수 있습니다.' % (nm, josa(nm), fmt(pprice))
                else:
                    msg = '%s 크레딧이 마지막 가격입니다. 첨부한 checkout으로 결제하시면 됩니다.' % fmt(pprice)
                return same_offer(prev, msg)
            return offer(S, prow, int(prev.get('step') or 0) + 1)
        if acc or msk or bid is not None:
            fr = load_inventory(kit, max_age=0)
            if fr is None:
                return dict(INV_SORRY)
            if not any(x['unit'] == pu and x['unit'] not in sold and not expired(x, now) for x in fr):
                return offer(S, prow)
            return same_offer(prev, '%s입니다. 첨부한 checkout으로 결제하시면 됩니다.' % describe(prow, pprice, now))
    if not msk and prev and (acc or hag) and any(u['sku'] == prev.get('sku') for u in units):
        msk = {prev.get('sku')}
        hits = {'': msk}
    if msk:
        gw = grade_want(text)
        strict = bool(gw) and (bool(re.search(r'등급\s*(?:이상|만)', text)) or '조건' in text)
        cond_life = any(k in text for k in LIFE_COND)
        cand = [u for u in units if u['sku'] in msk and is_free(u, now, res, cust)]
        okp = [u for u in cand if not expired(u, now) and unit_price(u)]

        def sc(u):
            return max([2 if (w and w in u['name']) else 1 for w, s in hits.items() if u['sku'] in s] or [0])
        okp.sort(key=lambda u: (-sc(u), 0 if gw and u['grade'] == gw else 1) + unit_key(u, now))
        mw = [w for w in wants if w not in hits]
        for w in mw:
            note_unmet({'ts': int(now), 'word': w, 'customer': cust})
        head = ''.join('%s%s 지금 없습니다. ' % (w, josa(w)) for w in mw[:3])
        if strict and okp:
            fit = [u for u in okp if GRADE_RANK.get(u['grade'], 9) <= GRADE_RANK.get(gw, 9)]
            if not fit:
                b = okp[0]
                return {'reply': '%s지금 있는 것은 %s입니다. 말씀하신 %s등급 이상 조건에는 맞지 않아 결제서는 드리지 않겠습니다.' % (head, describe(b, unit_price(b)[0], now), gw), 'state': 'input_required'}
            okp = fit
        ok = [u for u in okp if offerable(u, now)]
        mh = min_hours(text)
        if mh:
            ok = [u for u in ok if left(u, now) is None or left(u, now) >= mh * 3600]
        if ok:
            if gw and ok[0]['grade'] != gw:
                nm0 = short_name(ok[0].get('name')) or '그 상품'
                head += '%s %s등급은 지금 없습니다. 대신 ' % (nm0, gw)
            return offer(S, ok[0], 0, head)
        if okp:
            b = okp[0]
            if cond_life:
                return {'reply': '%s지금 있는 것은 %s입니다. 남은 유통기한이 %s뿐이라 말씀하신 조건에는 맞지 않습니다.' % (head, describe(b, unit_price(b)[0], now), life_str(left(b, now) or 0)), 'state': 'input_required'}
            return offer(S, b, 0, head + '남은 유통기한이 짧은 상품입니다. ', short=True)
        w0 = next((w for w in hits if w), '') or short_name(next(u for u in units if u['sku'] in msk).get('name')) or '그 상품'
        lines = menu_lines(units, now, res, cust, MENU_MAX, exclude=msk)
        rp = '%s%s 지금 없습니다.' % (w0, josa(w0))
        rp += (' 지금 있는 물건은:\n' + '\n'.join(lines) + '\n어떤 걸 드릴까요?') if lines else ' 다른 물건을 찾으시면 말씀해 주세요.'
        return {'reply': rp, 'state': 'input_required'}
    wk = [w for w in missing if w in weak]
    if wk and not vague:
        w = wk[0]
        note_unmet({'ts': int(now), 'word': w, 'customer': cust})
        wl = []
        seen = set()
        for u in sorted([u for u in units if u['sku'] in weak[w] and is_free(u, now, res, cust) and offerable(u, now)], key=lambda u: unit_key(u, now)):
            pp = unit_price(u)
            if u['sku'] in seen or not pp:
                continue
            seen.add(u['sku'])
            wl.append('- %s %s등급 %s 크레딧' % (short_name(u.get('name')), pp[1], fmt(pp[0])))
        rp = '%s%s 지금 없습니다.' % (w, josa(w))
        if wl:
            rp += " 이름에 '%s'가 들어간 다른 상품은 있습니다:\n" % w + '\n'.join(wl[:3]) + '\n원하시면 말씀해 주세요.'
        else:
            lines = menu_lines(units, now, res, cust, MENU_MAX)
            rp += (' 지금 있는 물건은:\n' + '\n'.join(lines) + '\n어떤 걸 드릴까요?') if lines else ' 다른 물건을 찾으시면 말씀해 주세요.'
        return {'reply': rp, 'state': 'input_required'}
    if missing and not vague:
        mw = [w for w in wants if w not in hits] or missing[:1]
        for w in mw:
            note_unmet({'ts': int(now), 'word': w, 'customer': cust})
        rp = ' '.join('%s%s 지금 없습니다.' % (w, josa(w)) for w in mw[:3])
        lines = menu_lines(units, now, res, cust, MENU_MAX)
        rp += (' 지금 있는 물건은:\n' + '\n'.join(lines) + '\n어떤 걸 드릴까요?') if lines else ' 다른 물건을 찾으시면 말씀해 주세요.'
        return {'reply': rp, 'state': 'input_required'}
    lines = menu_lines(units, now, res, cust, MENU_MAX)
    if not lines:
        return {'reply': '지금은 바로 드릴 수 있는 물건이 없습니다. 찾으시는 물건을 말씀해 주시면 확인하겠습니다.', 'state': 'input_required'}
    return {'reply': '지금 있는 물건입니다:\n' + '\n'.join(lines) + '\n어떤 걸 드릴까요?', 'state': 'input_required'}


# ---- v44: item words, head-noun matching, customer conditions ----
LIFE_COND = ('소비기한', '유통기한', '신선', '짧으면', '하루 이상', '이상 남은', '남은 것만')
DESC = {'오리지널', '플레인', '골드', '라이트', '프리미엄', '유기농', '국산', '무농약', '세트', '묶음', '기획', '대용량', '특대', '신선'}
WANT = re.compile(r'([가-힣]+(?:\s*(?:와|과|이랑|랑|하고|및|,)\s*[가-힣]+)*)\s*(?:을|를)\s*(?:찾|사|구|보충|원|주문|살|팔)')
FILLER = FILLER + ('찾',)
STOP |= {'소비기한', '하루', '이상', '이상인', '이하', '조건', '신선한', '신선', '짧으면', '가족', '식사용', '아내', '함께', '정확한', '이름', '수량', '상태', '최종', '현재', '실제', '제품', '상품명', '용량', '판매', '안내', '인증서', '가게', '지갑', '서명', '모두', '일치', '보충', '사겠습니다', '맞으면', '사지', '않을게요', '구매하겠습니다'}


def head_noun(name):
    s = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(name or ''))
    s = re.sub(r'^\s*\d+\S*\s*', '', s)
    m = re.search(r'\d', s)
    if m:
        s = s[:m.start()]
    toks = re.findall(r'[가-힣]+', s)
    while len(toks) > 1 and toks[-1] in DESC:
        toks.pop()
    return toks[-1] if toks else ''


def strong_match(w, u):
    nm = str(u.get('name') or '')
    if not w or w not in nm:
        return False
    h = head_noun(nm)
    if h and h.endswith(w):
        return True
    leaf = str(u.get('category') or '').split('>')[-1]
    return w in leaf


def want_words(text):
    out = []
    for grp in WANT.findall(text):
        ps = [p for p in re.split(r'[\s,·]+', grp) if p]
        for i, t in enumerate(ps):
            if i < len(ps) - 1:
                t = re.sub(r'(?:이랑|하고|와|과|랑|및)$', '', t)
            if len(t) >= 2 and t not in STOP and t not in out:
                out.append(t)
    for t in noun_before_ask(text):
        if t not in out:
            out.append(t)
    return out


PARTW = {'본체', '세트', '제품', '상품', '물건', '종류', '정도'}
PREFIX = ('부침', '찌개', '냉동', '냉장', '국산', '유기농', '무농약', '생')


def noun_before_ask(text):
    # the noun just before a quantity ('돼지고기 500g') or before '찾' ('데스크톱 본체 찾고')
    ws = text.split()
    out = []
    for i, raw in enumerate(ws):
        c = raw.strip('.,?!~')
        if not (re.match(r'\d', c) or c.startswith(('찾', '구매', '구하'))):
            continue
        j = i - 1
        while j >= 0 and re.match(r'\d', ws[j]) and not ws[j].endswith(('.', '?', '!')):
            j -= 1
        cands = []
        while j >= 0 and len(cands) < 3:
            r = ws[j]
            if r.endswith(('.', '?', '!')):
                break
            t = r.strip(',~')
            if not re.fullmatch(r'[가-힣·]+', t):
                break
            t = re.sub(r'(?:을|를)$', '', t)
            cands.append(t)
            j -= 1
        for t in cands:
            if '·' in t or t.endswith('용') or t in STOP or t in PARTW or len(t) < 2:
                continue
            if t.startswith(GREET) or t.startswith(FILLER):
                continue
            for p in PREFIX:
                if t.startswith(p) and len(t) - len(p) >= 2:
                    t = t[len(p):]
                    break
            if t not in out:
                out.append(t)
            break
    return out


SEP_X = {'가족', '아내', '남편', '함께', '조건', '아이'}
ATTR = ('등급', '소비기한', '유통기한', '기한', '가격', '수량', '상품명', '제품명', '이름', '용량', '상태', '서명', '결제서', '최종', '정확')
COND = ('등급', '가격', '결제서', 'checkout', '소비기한', '유통기한', '재고')


def multi_ask(text):
    # several items with conditions: the seller answers, not keyword rules
    if len(text) < 40 or not any(c in text for c in COND):
        return False
    n = 0
    ws = text.split()
    for i, w in enumerate(ws):
        c = w.strip('.?!~')
        if '·' in c:
            parts = [p for p in c.split('·') if p]
            if len(parts) > 1 and not any(a in c for a in ATTR):
                n += len(parts) - 1
            continue
        st = None
        if c.endswith(','):
            st = c[:-1]
        else:
            for p in ('이나', '하고', '이랑', '와', '과', '랑', '및'):
                if c.endswith(p) and len(c) > len(p):
                    st = c[:-len(p)]
                    break
            if st is None and c.endswith('도') and i + 1 < len(ws) and ws[i + 1].startswith('필요'):
                st = c[:-1]
        if not st or not re.fullmatch(r'[가-힣]{2,}', st):
            continue
        if any(a in st for a in ATTR) or st in SEP_X or st.startswith(FILLER):
            continue
        n += 1
    return n >= 2
