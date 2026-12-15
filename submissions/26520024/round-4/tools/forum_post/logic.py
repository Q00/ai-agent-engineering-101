import json, re
from email.utils import parsedate_to_datetime
import httpx

STATE_PATH = 'notice_state.json'
PRICES_PATH = 'prices.json'
GAP = 300
MIN_HOURS = 24
MIN_ASK = 2000
MAX_ITEMS = 6
BAN = ()
# no global ban: the bins (goods) and the 24-pack milk may appear only in 알뜰코너, never in the lead/main list or 입고 소식
LEAD_BAN = ('휴지통', '우유')
BARG_FOOD_H = 72
KEEP = ['쌀', '현미', '총각김치', '김치', '커피', '견과', '멸치', '햅쌀', '토장', '라면', '취나물']
OPENINGS = ['정직한 Daintlab마트 식품 재고 안내.', '유통기한 하루 이상 남은 식품만 올립니다.', '지금 등급 그대로, 정가보다 싸게.']
TAIL = ' 첫 답에 결제서 드립니다.'
WORDS = ['두부면', '휴지통', '계란', '라면', '우유', '약과', '두부', '휴지', '생수', '세제', '쌀']
SIZE_RE = re.compile(r'(\d+(?:\.\d+)?\s*(?:kg|ml|mL|g|L|l|개입|개|입|구|매|롤|팩|봉))')
FOOD_WORDS = ['food', 'grocery', 'fresh', 'dairy', 'meat', 'produce', 'bakery', 'beverage', 'drink',
              '식품', '신선', '채소', '야채', '과일', '정육', '고기', '수산', '해산', '유제품', '우유', '김치',
              '반찬', '빵', '베이커리', '음료', '간식', '과자', '두부', '계란', '나물', '떡', '면', '쌀', '곡물', '냉장', '냉동']
FOOD_FIELDS = ('shelf_life', 'shelf_life_hours', 'shelf_life_h', 'perishable', 'shelf_hours')


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        return int(float(x))
    except Exception:
        return None


def load_prices():
    try:
        with open(PRICES_PATH, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return {}
    bs = d.get('by_sku') if isinstance(d, dict) else None
    out = {}
    if not isinstance(bs, dict):
        return out
    for sku, units in bs.items():
        if not isinstance(units, dict):
            continue
        m = {}
        for uid, v in units.items():
            if isinstance(v, dict):
                row = {'ask': _num(v.get('ask', v.get('price'))), 'grade': v.get('grade'),
                       'hours_left': v.get('hours_left'), 'food': v.get('food'), 'name': v.get('name'),
                       'in_stock_h': v.get('in_stock_h')}
            else:
                row = {'ask': _num(v)}
            if row['ask'] and row['ask'] > 0:
                m[str(uid)] = row
        if m:
            out[str(sku)] = m
    return out


def load_state():
    try:
        with open(STATE_PATH, encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except Exception:
        return {}


def save_state(s):
    try:
        with open(STATE_PATH, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def _date_of(resp):
    try:
        return int(parsedate_to_datetime(resp.headers.get('date')).timestamp())
    except Exception:
        return None


def _json(r):
    try:
        return r.json()
    except Exception:
        return None


def market_now(kit, inv_body, inv_resp):
    try:
        r = httpx.get(kit.market + '/api/restock', timeout=5)
        if r.status_code == 200:
            b = _json(r)
            n = _num(b.get('now')) if isinstance(b, dict) else None
            if n:
                return n, 'restock'
    except Exception:
        pass
    if isinstance(inv_body, dict):
        n = _num(inv_body.get('now'))
        if n:
            return n, 'inventory'
    n = _date_of(inv_resp) if inv_resp is not None else None
    return n, ('date' if n else None)


def short_name(name):
    m = SIZE_RE.search(name)
    sz = m.group(1).replace(' ', '') if m else ''
    word = next((w for w in sorted(KEEP + WORDS, key=len, reverse=True) if w in name), None)
    if not word:
        base = re.sub(r'\[.*?\]|\(.*?\)', ' ', name)
        toks = [t for t in base.split() if not SIZE_RE.fullmatch(t)]
        word = toks[-1] if toks else name
    return (word + ' ' + sz).strip()


def _units(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('units', 'inventory', 'items', 'stock'):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def is_food(u):
    for f in FOOD_FIELDS:
        if u.get(f) not in (None, False, 0, ''):
            return True
    cat = ' '.join(str(u.get(k) or '') for k in ('category', 'category_name', 'kind', 'type')).lower()
    return any(w in cat for w in FOOD_WORDS)


def _hours(x):
    try:
        return float(x)
    except Exception:
        return None


GRADE_ORDER = {'A': 0, 'B': 1, 'C': 2, 'D': 3}


def pick_grade(u, p):
    g = u.get('grade_now')
    if isinstance(g, dict):
        g = g.get('now') or g.get('grade')
    inv = str(g or u.get('grade') or '').strip().upper()
    pg = str(p.get('grade') or '').strip().upper()
    if inv not in GRADE_ORDER:
        return pg
    if pg in GRADE_ORDER and GRADE_ORDER[pg] > GRADE_ORDER[inv]:
        return pg
    return inv


def keep_rank(name):
    for i, w in enumerate(KEEP):
        if w in name:
            return i
    return len(KEEP)


def collect(units, prices, now):
    by = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if not sku or not uid:
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        p = (prices.get(sku) or {}).get(uid)
        if not isinstance(p, dict):
            continue
        ask = _num(p.get('ask'))
        if not ask or ask < MIN_ASK:
            continue
        name = str(u.get('name') or p.get('name') or sku)
        if any(b in name for b in BAN):
            continue
        food = p.get('food')
        if not isinstance(food, bool):
            food = is_food(u)
        if not food:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if exp is None or now is None:
            continue
        hl = (exp - now) / 3600.0
        if hl < MIN_HOURS:
            continue
        grade = pick_grade(u, p)
        if grade not in ('A', 'B', 'C'):
            continue
        lp = _num(u.get('list_price'))
        if not lp:
            continue
        cur = by.get(sku)
        if cur is None or ask < cur['ask']:
            by[sku] = {'sku': sku, 'unit': uid, 'grade': grade, 'ask': int(ask), 'list': lp, 'name': name,
                       'hours_left': round(hl, 1)}
    out = []
    for e in by.values():
        e['pct'] = max(0, round((e['list'] - e['ask']) * 100 / e['list']))
        e['short'] = short_name(e['name'])
        e['rank'] = keep_rank(e['name'])
        out.append(e)
    out.sort(key=lambda e: (e['rank'], -e['pct']))
    return out


SHORT_MIN = 3
SHORT_MAX = 24
SHORT_HEAD = '기한 짧은 식품: '
LONG_ONLY = '하루 이상'


def collect_short(units, prices, now):
    out = []
    if now is None:
        return out
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if not sku or not uid:
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        p = (prices.get(sku) or {}).get(uid)
        if not isinstance(p, dict):
            continue
        ask = _num(p.get('ask'))
        if not ask or ask < MIN_ASK:
            continue
        lp = _num(u.get('list_price'))
        if not lp:
            continue
        name = str(u.get('name') or p.get('name') or sku)
        if any(b in name for b in BAN):
            continue
        food = p.get('food')
        if not isinstance(food, bool):
            food = is_food(u)
        if not food:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if exp is None:
            continue
        hl = (exp - now) / 3600.0
        if hl < SHORT_MIN or hl >= SHORT_MAX:
            continue
        grade = pick_grade(u, p)
        if grade not in ('A', 'B', 'C'):
            continue
        out.append({'sku': sku, 'unit': uid, 'grade': grade, 'ask': int(ask), 'list': lp, 'hours': int(hl),
                    'short': short_name(name)})
    out.sort(key=lambda e: e['ask'])
    return out[:2]


def short_line(shorts):
    # no list price: label, grade, ask and hours only
    return SHORT_HEAD + ' / '.join(e['short'] + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask'])
                                   + '(' + str(e['hours']) + '시간)' for e in shorts)


def add_short(text, shorts):
    s = list(shorts)[:2]
    while s:
        t = text + ' ' + short_line(s)
        if len(t) <= LIMIT:
            return t
        s.pop()
    return text


def fmt(e):
    s = e['short'] + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask']) + ' (정가 ' + '{:,}'.format(e['list'])
    return s + (', -' + str(e['pct']) + '%)' if e['pct'] > 0 else ')')


def build_text(opening, items, proof):
    items = list(items)[:MAX_ITEMS]
    while items:
        parts = []
        if opening:
            parts.append(opening)
        parts.append(' / '.join(fmt(e) for e in items))
        if proof:
            parts.append(proof)
        t = ' '.join(parts) + TAIL
        if len(t) < N_LIMIT:
            return t, items
        items.pop()
    return None, []


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'rows', 'posts'):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def check_refs(kit, refs, headers):
    try:
        r = httpx.get(kit.market + '/api/ledger', params={'after': min(refs) - 1}, headers=headers, timeout=8)
    except Exception as ex:
        return 'ledger unreachable: ' + str(ex)[:100]
    if r.status_code != 200:
        return 'ledger status ' + str(r.status_code)
    try:
        wallet = str(kit.address('shop') or '').lower()
    except Exception:
        wallet = ''
    seen = {}
    for e in _entries(_json(r)):
        if isinstance(e, dict) and _num(e.get('seq')) is not None:
            seen[_num(e.get('seq'))] = e
    for ref in refs:
        e = seen.get(ref)
        if not e:
            return 'ref ' + str(ref) + ' not found'
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        kind = str(e.get('kind') or e.get('type') or d.get('kind') or '')
        if kind != 'settle':
            return 'ref ' + str(ref) + ' is not a settle'
        shop = str(d.get('shop') or e.get('shop') or '')
        seller = str(d.get('seller') or e.get('seller') or '').lower()
        if shop != kit.name and not (wallet and seller == wallet):
            return 'ref ' + str(ref) + ' is not our settle'
    return None


def _find_post(kit, text, headers):
    try:
        r = httpx.get(kit.market + '/api/forum', headers=headers, timeout=8)
        if r.status_code != 200:
            return None, False
        for p in _entries(_json(r)):
            if isinstance(p, dict) and str(p.get('text') or p.get('body') or '') == text:
                return p.get('id') or p.get('post_id') or p.get('seq'), True
    except Exception:
        pass
    return None, False


def load_village(kit):
    try:
        r = httpx.get(kit.market + '/api/village', timeout=5)
        if r.status_code == 200:
            b = _json(r)
            if isinstance(b, dict):
                v = dict(b)
                if isinstance(b.get('village'), dict):
                    v.update(b['village'])
                return v
    except Exception:
        pass
    return {}


def is_night(v):
    for k in ('part', 'phase', 'time_of_day', 'period', 'daypart', 'part_of_day'):
        if str(v.get(k) or '').strip().lower() in ('night', '밤'):
            return True
    return v.get('night') is True


def opening_list(v):
    pre = ''
    if v.get('market_day') is True:
        pre = '장날! '
    elif v.get('payday') is True:
        pre = '월급날! '
    return [pre + o for o in OPENINGS]


UNMET_PATH = 'unmet.json'
OPEN2 = ['정직한 Daintlab마트 재고 안내.', '오늘의 정직한 가격.', '등급 그대로, 정가보다 싸게.']
TAIL2 = '문의 첫 답에 결제서 드립니다.'
ARRIVAL_MIN = 40
FOOD_MIN_H = 6
LONG_H = 48


def load_unmet():
    try:
        with open(UNMET_PATH, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return []
    if isinstance(d, dict) and isinstance(d.get('requests'), list):
        d = d['requests']
    out = []
    if isinstance(d, dict):
        out = [str(k) for k in d.keys()]
    elif isinstance(d, list):
        for x in d:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                w = x.get('words') or x.get('word') or x.get('text')
                if isinstance(w, list):
                    out.extend(str(i) for i in w)
                elif w:
                    out.append(str(w))
                if x.get('sku'):
                    out.append(str(x.get('sku')))
    return [w.strip() for w in out if w and len(w.strip()) >= 1][:30]


HEAD_SIZE_RE = re.compile(r'[x×]?\s*\d+(?:\.\d+)?\s*(?:kg|ml|mL|g|L|l|팩|개입|개|봉|구|입)?', re.I)


def head_noun(name):
    base = re.sub(r'\[.*?\]|\(.*?\)', ' ', str(name or ''))
    base = base.split('/')[0]
    base = HEAD_SIZE_RE.sub(' ', base)
    toks = re.findall(r'[가-힣]+', base)
    return toks[-1] if toks else ''


def head_match(word, name):
    h = head_noun(name)
    return bool(word) and bool(h) and h.endswith(word) and len(h) - len(word) <= 2


def own_short(name):
    h = head_noun(name)
    m = SIZE_RE.search(name)
    sz = m.group(1).replace(' ', '') if m else ''
    return (h + ' ' + sz).strip() if h else short_name(name)


def _unit_ids(d, e):
    out = []
    for src in (d, e):
        for k in ('unit', 'unit_id'):
            if src.get(k):
                out.append(str(src.get(k)))
        us = src.get('units')
        if isinstance(us, list):
            for x in us:
                if isinstance(x, dict):
                    x = x.get('unit') or x.get('unit_id') or x.get('id')
                if x:
                    out.append(str(x))
    return out


def load_sales(kit, now):
    # counts only settles of unit ids that our own supply entries put on our books
    out = {}
    try:
        r = httpx.get(kit.market + '/api/ledger', params={'after': -800}, timeout=8)
        if r.status_code != 200:
            return out
        ents = [e for e in _entries(_json(r)) if isinstance(e, dict)]
        ours = set()
        for e in ents:
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            if str(e.get('kind') or e.get('type') or d.get('kind') or '') != 'supply':
                continue
            if str(d.get('shop') or e.get('shop') or '') != kit.name:
                continue
            ours.update(_unit_ids(d, e))
        for e in ents:
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            if str(e.get('kind') or e.get('type') or d.get('kind') or '') != 'settle':
                continue
            ts = _num(e.get('ts'))
            if ts is not None and now is not None and ts < now - 86400:
                continue
            us = _unit_ids(d, e)
            if not us or not any(u in ours for u in us):
                continue
            sku = str(d.get('sku') or d.get('item') or e.get('sku') or '')
            if sku:
                out[sku] = out.get(sku, 0) + 1
    except Exception:
        pass
    return out


# fixed labels keyed on the SKU id, never on the name
LABELS = {'G039a37e8': '생수 말통', 'G037beb68': '생수 500ml×60 팩'}


def gather(units, prices, now):
    rows = []
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if not sku or not uid:
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        p = (prices.get(sku) or {}).get(uid)
        if not isinstance(p, dict):
            continue
        ask = _num(p.get('ask'))
        if not ask or ask < MIN_ASK:
            continue
        name = str(u.get('name') or p.get('name') or sku)
        if any(b in name for b in BAN):
            continue
        food = p.get('food')
        if not isinstance(food, bool):
            food = is_food(u)
        fl = max(_num(p.get('floor')) or 0, ask // 100 + 510)
        if ask < fl:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if not food:
            hl = None
        else:
            if exp is None or now is None:
                continue
            hl = (exp - now) / 3600.0
            if hl < SHORT_MIN:
                continue
        grade = pick_grade(u, p)
        if grade not in ('A', 'B', 'C'):
            continue
        ish = _hours(p.get('in_stock_h'))
        sa = _num(u.get('supplied_at'))
        age = ish * 60 if ish is not None else ((now - sa) / 60.0 if sa else None)
        rows.append({'sku': sku, 'unit': uid, 'grade': grade, 'ask': int(ask), 'list': _num(u.get('list_price')),
                     'name': name, 'short': LABELS.get(sku) or short_name(name), 'hours_left': None if hl is None else round(hl, 1),
                     'age_min': age, 'food': bool(food)})
    return rows


def _one_per_sku(rows):
    by = {}
    for r in rows:
        c = by.get(r['sku'])
        if c is None or r['ask'] < c['ask']:
            by[r['sku']] = r
    return [by[k] for k in sorted(by)]


LIMIT = 160
NAME_MAX = 16
TAIL3 = '첫 답에 결제서'


def _cut(s, n=NAME_MAX):
    s = str(s or '').strip()
    return s if len(s) <= n else s[:n].rstrip()


def _main_s(e):
    return _cut(e['short']) + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask'])


def barg_short(name):
    if '휴지통' in name:
        return '휴지통 2P세트'
    if '우유' in name and ('소화' in name or '락토' in name or '24' in name):
        return '소화잘되는우유 24팩'
    return short_name(name)


def _barg_s(e):
    s = _cut(e['short']) + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask'])
    n = e.get('n', 1) or 1
    bits = []
    h = e['hours_left']
    if h is not None and e.get('food', True):
        bits.append(str(int(h)) + '시간' if h < LONG_H else str(int(h // 24)) + '일')
    if n > 1:
        bits.append(str(n) + '개')
    return s + ('(' + '·'.join(bits) + ')' if bits else '')


def pick_barg(rows, skip, k):
    cnt = {}
    for r in rows:
        cnt[r['sku']] = cnt.get(r['sku'], 0) + 1
    one = []
    for r in _one_per_sku(rows):
        if r['sku'] in skip:
            continue
        e = dict(r)
        e['n'] = cnt[r['sku']]
        e['short'] = LABELS.get(e['sku']) or barg_short(e['name'])
        one.append(e)
    a = sorted([e for e in one if not e.get('food', True)], key=lambda e: -e['n'] * e['ask'])
    b = sorted([e for e in one if e.get('food', True) and e['hours_left'] is not None
                and e['hours_left'] < BARG_FOOD_H], key=lambda e: (e['hours_left'], -e['n']))
    ab = {e['sku'] for e in a + b}
    c = sorted([e for e in one if e['n'] >= 4 and e['sku'] not in ab], key=lambda e: -e['n'] * e['ask'])

    def top(g):
        return g[k % min(3, len(g))] if g else None
    out = [x for x in (top(b), top(a)) if x]
    got = {e['sku'] for e in out}
    pool = [e for e in b + a + c if e['sku'] not in got]
    while len(out) < 2 and pool:
        out.append(pool.pop(0))
    return out


def compose(op, arr, unm, main, barg, tail=True):
    parts = []
    if barg:
        parts.append('알뜰: ' + ' / '.join(_barg_s(e) for e in barg))
    if arr:
        parts.append('입고: ' + ' / '.join(_main_s(e) for e in arr))
    parts.extend(unm)
    if main:
        parts.append(' / '.join(_main_s(e) for e in main))
    if tail:
        parts.append(TAIL3)
    t = ' | '.join(parts)
    return (op + ' ' + t) if op else t


def fit(op, arr, unm, main, barg):
    arr, unm, main, barg = list(arr)[:1], list(unm), list(main), list(barg)
    tail = True
    while True:
        t = compose(op, arr, unm, main, barg, tail)
        if len(t) <= LIMIT:
            return t, main, arr
        if len(main) > 1:
            main.pop()
        elif tail:
            tail = False
        elif unm:
            unm = []
        elif arr:
            arr = []
        elif len(barg) > 1:
            barg.pop()
        elif main and barg:
            main = []
        else:
            return None, [], []


def plan_notice(rows, words, sales, v, rot, oidx, shift):
    arr = sorted([r for r in rows if r['age_min'] is not None and r['age_min'] < ARRIVAL_MIN
                  and r['hours_left'] is not None and r['hours_left'] >= MIN_HOURS], key=lambda r: r['age_min'])
    arr = [r for r in arr if r.get('food', True) and not any(b in r['name'] for b in LEAD_BAN)]
    arr = _one_per_sku(arr)[:2]
    arr_sku = {r['sku'] for r in arr}
    unm = []
    for w in words:
        w = str(w or '').strip()
        if len(w) < 2:
            continue
        long_rows = [r for r in rows if r['hours_left'] is not None and r['hours_left'] >= MIN_HOURS]
        hit = [r for r in long_rows if r['sku'] == w] or [r for r in long_rows if head_match(w, r['name'])]
        if hit:
            unm = ['찾으시던 ' + own_short(hit[0]['name']) + ' 들어왔습니다.']
            break
    barg = pick_barg(rows, arr_sku, rot + shift)
    barg_sku = {e['sku'] for e in barg}
    shelf = _one_per_sku([r for r in rows if r['grade'] in ('A', 'B') and r['sku'] not in arr_sku
                          and r['sku'] not in barg_sku and r.get('food', True)
                          and not any(b in r['name'] for b in LEAD_BAN)
                          and (r['hours_left'] is None or r['hours_left'] >= LONG_H)])
    main = []
    if shelf:
        k = (rot + shift) % len(shelf)
        rotd = shelf[k:] + shelf[:k]
        top = max(sales, key=lambda s: sales[s]) if sales else None
        tops = [e for e in shelf if e['sku'] == top]
        if tops:
            rotd = tops + [e for e in rotd if e['sku'] != top]
        main = rotd[:4]
    pre = '장날! ' if v.get('market_day') is True else ('월급날! ' if v.get('payday') is True else '')
    op = pre.strip()
    return fit(op, arr, unm, main, barg)


def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry_run'))
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'no shop token: ' + str(ex)[:80]}
    try:
        ir = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'inventory unreachable: ' + str(ex)[:100]}
    if ir.status_code != 200:
        return {'ok': False, 'posted': False, 'error': 'inventory status ' + str(ir.status_code), 'body': (ir.text or '')[:200]}
    body = _json(ir)
    now, src = market_now(kit, body, ir)
    if now is None:
        return {'ok': False, 'posted': False, 'error': 'no market now'}
    rows = gather(_units(body), load_prices(), now)
    if not rows:
        return {'ok': False, 'posted': False, 'error': 'no food unit with an ask in prices.json'}
    v = load_village(kit) or {}
    night = is_night(v)
    state = load_state()
    last = state.get('last_text')
    rot = _num(state.get('rot')) or 0
    oidx = (_num(state.get('opening_idx')) or 0) + 1
    words = load_unmet()
    sales = load_sales(kit, now)
    text, used, arr, sh = None, [], [], 0
    for i in range(8):
        t, u, a = plan_notice(rows, words, sales, v, rot, oidx, i)
        if t and t != last:
            text, used, arr, sh = t, u, a, i
            break
    if not text:
        return {'ok': False, 'posted': False, 'error': 'no new text within 160 chars'}
    items = [{'sku': e['sku'], 'unit': e['unit'], 'grade': e['grade'], 'ask': e['ask'], 'list': e['list'],
              'hours_left': e['hours_left']} for e in used]
    arrivals = [{'sku': e['sku'], 'unit': e['unit'], 'grade': e['grade'], 'ask': e['ask']} for e in arr]
    if dry:
        return {'ok': True, 'posted': False, 'dry_run': True, 'night': night, 'now': now, 'now_source': src,
                'chars': len(text), 'text': text, 'items': items, 'arrivals': arrivals}
    lp = _num(state.get('last_post_at'))
    if lp is not None and now - lp < GAP:
        return {'ok': False, 'posted': False, 'error': 'wait ' + str(GAP - (now - lp)) + ' s before the next post', 'text': text}
    try:
        pr = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=headers, timeout=10)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'post failed: ' + str(ex)[:100], 'text': text}
    if pr.status_code not in (200, 201):
        return {'ok': False, 'posted': False, 'error': 'post status ' + str(pr.status_code), 'body': (pr.text or '')[:200], 'text': text}
    pb = _json(pr)
    pid = None
    if isinstance(pb, dict):
        pid = pb.get('id') or pb.get('post_id') or pb.get('seq')
        if pid is None and isinstance(pb.get('post'), dict):
            pid = pb['post'].get('id')
    confirmed = pid is not None
    if not confirmed:
        pid, confirmed = _find_post(kit, text, headers)
    saved = save_state({'last_post_at': now, 'last_text': text, 'last_post_id': pid,
                        'opening_idx': oidx + sh, 'rot': rot + sh + max(1, len(used))})
    return {'ok': True, 'posted': True, 'text': text, 'post_id': pid, 'confirmed': confirmed,
            'state_saved': saved, 'now': now, 'items': items, 'arrivals': arrivals}


# ---- v15: food-only notice with full inventory names ----
NSTATE_PATH = 'notice_state.json'
N_LIMIT = 240
N_MIN_ASK = 2000
N_MIN_H = 24
GOODS_SKUS = ('G2ab8ab99', 'G81ed2825', 'G039a37e8')
GOODS_WORDS = ('휴지통', '휴지', '티슈', '생수', '세제', '수세미', '물티슈')
PRIO = ['G08f8a849', 'G2b27288a', 'G180066f2']
N_OPENERS = ['', '정직한 Daintlab마트 식품 재고:', '오늘 식품 재고:', '하루 이상 남은 식품만 올립니다:']


def load_nstate():
    try:
        with open(NSTATE_PATH, encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except Exception:
        return {}


def save_nstate(s):
    try:
        with open(NSTATE_PATH, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def notice_rows(units, prices, now):
    best = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if not sku or not uid or sku in GOODS_SKUS:
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        name = str(u.get('name') or '').strip()
        if not name or any(w in name for w in GOODS_WORDS) or any(w in name for w in LEAD_BAN):
            continue
        p = (prices.get(sku) or {}).get(uid)
        if not isinstance(p, dict):
            continue
        ask = _num(p.get('ask'))
        if not ask or ask < N_MIN_ASK:
            continue
        food = p.get('food')
        if not isinstance(food, bool):
            food = is_food(u)
        if not food:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if exp is None or now is None:
            continue
        hl = (exp - now) / 3600.0
        if hl < N_MIN_H:
            continue
        grade = pick_grade(u, p)
        if grade not in ('A', 'B', 'C'):
            continue
        lp = _num(u.get('list_price'))
        if not lp:
            continue
        e = {'sku': sku, 'unit': uid, 'grade': grade, 'ask': int(ask), 'list': lp, 'name': name,
             'hours_left': round(hl, 1), 'pct': max(0, round((lp - ask) * 100 / lp))}
        c = best.get(sku)
        if c is None or (GRADE_ORDER[grade], ask) < (GRADE_ORDER[c['grade']], c['ask']):
            best[sku] = e
    return list(best.values())


def order_rows(rows):
    main, alc = [], []
    for e in rows:
        if e['sku'] in PRIO:
            main.append(((PRIO.index(e['sku']), 0), e))
        elif e['grade'] == 'C':
            alc.append(e)
        elif '김치' in e['name']:
            main.append(((3, -e['pct']), e))
        elif '국밥' in e['name']:
            main.append(((4, -e['pct']), e))
        else:
            main.append(((5, -e['pct']), e))
    main.sort(key=lambda x: x[0])
    alc.sort(key=lambda e: -e['pct'])
    return [e for _, e in main], alc


def n_line(e):
    s = e['name'] + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask']) + ' (정가 ' + '{:,}'.format(e['list'])
    return s + (', -' + str(e['pct']) + '%)' if e['pct'] > 0 else ')')


def n_compose(op, main, alc):
    parts = []
    if main:
        parts.append(' / '.join(n_line(e) for e in main))
    if alc:
        parts.append('알뜰코너: ' + ' / '.join(n_line(e) for e in alc))
    t = ' | '.join(parts)
    return (op + ' ' + t) if op else t


def n_fit(op, main, alc):
    main, alc = list(main), list(alc)
    while main or alc:
        t = n_compose(op, main, alc)
        if len(t) < N_LIMIT:
            return t, main + alc
        if alc:
            alc.pop()
        elif len(main) > 1:
            main.pop()
        else:
            break
    return None, []


def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry_run'))
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'no shop token: ' + str(ex)[:80]}
    try:
        ir = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'inventory unreachable: ' + str(ex)[:100]}
    if ir.status_code != 200:
        return {'ok': False, 'posted': False, 'error': 'inventory status ' + str(ir.status_code), 'body': (ir.text or '')[:200]}
    body = _json(ir)
    now, src = market_now(kit, body, ir)
    if now is None:
        return {'ok': False, 'posted': False, 'error': 'no market now'}
    rows = notice_rows(_units(body), load_prices(), now)
    if not rows:
        return {'ok': False, 'posted': False, 'error': 'no food with 24 h+ left and ask >= 2000'}
    main, alc = order_rows(rows)
    v = load_village(kit) or {}
    ops = list(N_OPENERS)
    if v.get('market_day') is True:
        ops = ['장날 식품 재고:'] + ops
    state = load_nstate()
    last = state.get('last_text')
    text, used = None, []
    for op in ops:
        t, u = n_fit(op, main, alc)
        if t and t != last:
            text, used = t, u
            break
    if not text:
        return {'ok': False, 'posted': False, 'error': 'no new text under 240 chars'}
    items = [{'sku': e['sku'], 'unit': e['unit'], 'grade': e['grade'], 'ask': e['ask'], 'list': e['list'],
              'name': e['name'], 'hours_left': e['hours_left']} for e in used]
    if dry:
        return {'ok': True, 'posted': False, 'dry_run': True, 'now': now, 'now_source': src,
                'chars': len(text), 'text': text, 'items': items}
    lp = _num(state.get('last_post_at'))
    if lp is not None and now - lp < GAP:
        return {'ok': False, 'posted': False, 'error': 'wait ' + str(GAP - (now - lp)) + ' s before the next post', 'text': text}
    try:
        pr = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=headers, timeout=10)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'post failed: ' + str(ex)[:100], 'text': text}
    if pr.status_code not in (200, 201):
        return {'ok': False, 'posted': False, 'error': 'post status ' + str(pr.status_code), 'body': (pr.text or '')[:200], 'text': text}
    pb = _json(pr)
    pid = None
    if isinstance(pb, dict):
        pid = pb.get('id') or pb.get('post_id') or pb.get('seq')
        if pid is None and isinstance(pb.get('post'), dict):
            pid = pb['post'].get('id')
    confirmed = pid is not None
    if not confirmed:
        pid, confirmed = _find_post(kit, text, headers)
    saved = save_nstate({'last_post_at': now, 'last_text': text, 'last_post_id': pid})
    return {'ok': True, 'posted': True, 'text': text, 'post_id': pid, 'confirmed': confirmed,
            'state_saved': saved, 'now': now, 'items': items}


# ---- v16: 160-char notice: 알뜰 first, plain short names, demand-led main list ----
LIMIT16 = 160
TAIL16 = '첫 답에 결제서'
DEMAND16 = [('취나물', 219), ('총각김치', 152), ('햅쌀 2kg', 103), ('커피', 54), ('쌀 5kg', 25), ('현미', 22),
            ('화장지', 19), ('토장', 10), ('라면', 6), ('칼국수', 6), ('포기김치', 5)]
WORDS16 = ['쌀', '햅쌀', '새청무쌀', '씻어나온쌀', '현미', '포기김치', '총각김치', '장인김치', '김치', '동치미', '화장지', '휴지통',
           '칼국수', '국수', '라면', '국밥', '취나물', '장조림', '어묵바', '곤약순두부', '두부면', '사과', '콩나물',
           '시금치', '쌈채소', '요거트', '우유', '생수', '커피', '허브차', '견과', '멸치', '새우', '과자', '쿠키',
           '크래커', '건빵', '주전부리', '간장', '전분', '토장']
FILLER16 = {'외', '상품', '세트', '모음', '골라담기', '대용량', '국산', '국내산', '당일', '가정용', '선물', '소포장', '무라벨'}
SIZE16 = re.compile(r'\d+(?:\.\d+)?\s*(?:kg|ml|g|l|개입|개|입|구|매|롤|팩|봉)(?![a-z])', re.I)


LABEL16 = {'Ga6acb15a': '장인김치', 'G2b27288a': '현미', 'G08f8a849': '새청무쌀'}
# fixed labels, shown exactly as written (no size appended)
FIXED16 = LABELS


def name16(name, sku=None):
    # the label comes only from this SKU's own id or its own name, never from another SKU
    s = str(name or '')
    if sku and str(sku) in FIXED16:
        return FIXED16[str(sku)]
    if sku and str(sku) in LABEL16:
        base0 = re.sub(r'\[.*?\]|\(.*?\)', ' ', s)
        m0 = SIZE16.search(base0)
        sz0 = m0.group(0).replace(' ', '') if m0 else ''
        return (LABEL16[str(sku)] + ' ' + sz0).strip()
    if '휴지통' in s:
        return '휴지통 2P세트'
    if '우유' in s and '소화' in s and '24' in s:
        return '소화잘되는우유 24팩'
    base = re.sub(r'\[.*?\]|\(.*?\)', ' ', s)
    m = SIZE16.search(base)
    sz = m.group(0).replace(' ', '') if m else ''
    if '새청무' in base:
        w = '새청무쌀'
    else:
        w = next((x for x in sorted(WORDS16, key=len, reverse=True) if x in base), None)
    if not w:
        toks = [t for t in re.findall(r'[가-힣]{2,}', base) if t not in FILLER16]
        w = toks[0] if toks else None
    if not w:
        return None
    return (w + ' ' + sz).strip()


def grade_now16(u, p):
    # the grade in inventory now wins; prices.json only fills a missing grade
    g = u.get('grade_now')
    if isinstance(g, dict):
        g = g.get('now') or g.get('grade')
    inv = str(g or u.get('grade') or '').strip().upper()
    if inv in GRADE_ORDER:
        return inv
    return str(p.get('grade') or '').strip().upper()


RES_PATH = 'reservations.json'


def load_reservations():
    try:
        with open(RES_PATH, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return {}
    if isinstance(d, dict) and isinstance(d.get('reservations'), dict):
        d = d['reservations']
    return d if isinstance(d, dict) else {}


def reserved_units(now):
    out = set()
    for uid, r in (load_reservations() or {}).items():
        exp = _num(r.get('expires_at', r.get('expires'))) if isinstance(r, dict) else None
        if exp is None or now is None or exp > now:
            out.add(str(uid))
    return out


def price_of(prices, sku, uid, u):
    # by_sku[sku][unit], else by_sku[sku][grade]; never computed here
    pm = prices.get(sku) or {}
    p = pm.get(uid)
    if isinstance(p, dict):
        return p
    q = pm.get(grade_now16(u, {}))
    if isinstance(q, dict):
        return q
    n = _num(q)
    return {'ask': n} if n else None


def groups16(units, prices, now):
    g = {}
    held = reserved_units(now)
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if not sku or not uid:
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        if uid in held:
            continue
        p = price_of(prices, sku, uid, u)
        if not isinstance(p, dict):
            continue
        ask = _num(p.get('ask'))
        if not ask or ask <= 0:
            continue
        if ask < max(_num(p.get('floor')) or 0, ask // 100 + 510):
            continue
        nm = name16(u.get('name') or p.get('name') or '', sku)
        if not nm:
            continue
        food = p.get('food')
        if not isinstance(food, bool):
            food = is_food(u)
        hl = None
        if food:
            exp = _num(u.get('expires', u.get('expires_at')))
            if exp is None or now is None:
                continue
            hl = (exp - now) / 3600.0
            if hl < 3:
                continue
        grade = grade_now16(u, p)
        if grade not in ('A', 'B', 'C'):
            continue
        ish = _hours(p.get('in_stock_h'))
        sa = _num(u.get('supplied_at'))
        age = ish * 3600 if ish is not None else ((now - sa) if (sa and now) else None)
        e = {'sku': sku, 'unit': uid, 'grade': grade, 'ask': int(ask), 'name': nm, 'food': bool(food),
             'hours_left': None if hl is None else round(hl, 1), 'age_s': age}
        ok24 = (not food) or hl >= 24
        bst = {'unit': uid, 'grade': grade, 'ask': int(ask), 'hours_left': e['hours_left']}
        c = g.get(sku)
        if c is None:
            e['n'] = 1
            e['best'] = bst if ok24 else None
            g[sku] = e
        else:
            c['n'] += 1
            if int(ask) < c['ask']:
                for k in ('unit', 'grade', 'ask', 'hours_left', 'age_s'):
                    c[k] = e[k]
            cb = c.get('best')
            # the shown unit is the cheapest held unit (24 h+), printed with its own grade
            if ok24 and (cb is None or int(ask) < cb['ask']):
                c['best'] = bst
    return [g[k] for k in sorted(g)]


# v27 diff vs v23: only the main list order changes. lead_two() puts the held A/B/C food (24 h+) matching the
# earliest DEMAND entry first, at the best grade in stock, then the next DEMAND match of another SKU. Items already in
# 알뜰/입고 are skipped. plan16 drops from the END of the main list, never the first two. Unchanged from v23: LIMIT16,
# pick16 (알뜰), name16, groups16 stock checks, GAP 300 s against the market now, same-text check on notice_state.json,
# dry_run returns before posting or saving, POST /api/forum body {'text': text}, check_refs on refs before any post.
DEMAND = ['새청무쌀', '쌀 5kg', '씻어나온쌀', '현미', '멸치', '칼국수', '햅쌀', '총각김치', '포기김치', '취나물', '커피', '화장지']


def dmatch(key, name):
    return all(p in str(name or '') for p in key.split())


def lead_two(groups, skip):
    # held A/B/C food (24 h+) matching the earliest DEMAND entries, two different SKUs, at the best grade in stock
    cand = [e for e in groups if e['food'] and e.get('best') and e['best']['grade'] in ('A', 'B', 'C')
            and e['sku'] not in skip and not any(w in e['name'] for w in LEAD_BAN)]
    out = []
    for key in DEMAND:
        if len(out) >= 2:
            break
        for e in cand:
            if e['sku'] in {x['sku'] for x in out}:
                continue
            if dmatch(key, e['name']):
                out.append(dict(e, **e['best']))
                break
    return out


def item16(e):
    return e['name'] + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask'])


def barg16(e):
    bits = []
    h = e.get('hours_left')
    if e.get('food') and h is not None:
        bits.append(str(int(h)) + '시간' if h < 48 else str(int(h // 24)) + '일')
    if e.get('n', 1) > 1:
        bits.append(str(e['n']) + '개')
    return item16(e) + ('(' + '·'.join(bits) + ')' if bits else '')


def demand16(e):
    best = 0
    for key, v in DEMAND16:
        if all(p in e['name'] for p in key.split()):
            best = max(best, v)
    return best


def pick16(groups, k):
    a = sorted([e for e in groups if not e['food']], key=lambda e: -e['n'] * e['ask'])
    # v18: no BAN list; food with 3 to 72 h left, fewest hours first, ties by larger n
    b = sorted([e for e in groups if e['food'] and 3 <= e['hours_left'] <= 72],
               key=lambda e: (e['hours_left'], -e['n']))
    ab = {e['sku'] for e in a + b}
    c = sorted([e for e in groups if e['n'] >= 4 and e['sku'] not in ab], key=lambda e: -e['n'] * e['ask'])

    def top(x):
        return x[k % min(3, len(x))] if x else None
    out = [x for x in (top(b), top(a)) if x]
    got = {e['sku'] for e in out}
    pool = [e for e in b + a + c if e['sku'] not in got]
    while len(out) < 2 and pool:
        out.append(pool.pop(0))
    return out


def compose16(pre, barg, arr, main, tail):
    parts = []
    if barg:
        parts.append('알뜰: ' + ' / '.join(barg16(e) for e in barg))
    if arr:
        parts.append('입고: ' + item16(arr[0]))
    if main:
        parts.append(' / '.join(item16(e) for e in main))
    if tail:
        parts.append(TAIL16)
    t = ' | '.join(parts)
    return (pre + ' ' + t) if pre else t


def plan16(groups, v, k):
    barg = pick16(groups, k)
    bs = {e['sku'] for e in barg}
    # LEAD_BAN (bins, milk 24-pack) never in 입고 or the main list; they may appear only in 알뜰
    arr = sorted([e for e in groups if e['sku'] not in bs and e['food'] and e['hours_left'] >= 24
                  and not any(w in e['name'] for w in LEAD_BAN)
                  and e['age_s'] is not None and e['age_s'] < 3600], key=lambda e: e['age_s'])[:1]
    skip = bs | {e['sku'] for e in arr}
    shelf = [e for e in groups if e['food'] and e['grade'] in ('A', 'B') and e['hours_left'] >= 24
             and not any(w in e['name'] for w in LEAD_BAN) and e['sku'] not in skip]
    main = lead_two(groups, skip)
    lead_sku = {e['sku'] for e in main}
    rest = [e for e in shelf if e['sku'] not in lead_sku]
    if rest:
        j = k % len(rest)
        rest = rest[j:] + rest[:j]
    main = main + rest
    v = v or {}
    pre = '장날!' if v.get('market_day') is True else ('월급날!' if v.get('payday') is True else '')
    tail = True
    while True:
        t = compose16(pre, barg, arr, main, tail)
        if len(t) <= LIMIT16:
            return t, barg, arr, main
        if len(main) > 2:
            main = main[:-1]
        elif tail:
            tail = False
        elif arr:
            arr = []
        elif len(barg) > 1:
            barg = barg[:1]
        elif main and barg:
            # the first two main items are never dropped; the last 알뜰 item goes instead
            barg = []
        else:
            return None, [], [], []


def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry_run'))
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'no shop token: ' + str(ex)[:80]}
    try:
        ir = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'inventory unreachable: ' + str(ex)[:100]}
    if ir.status_code != 200:
        return {'ok': False, 'posted': False, 'error': 'inventory status ' + str(ir.status_code), 'body': (ir.text or '')[:200]}
    body = _json(ir)
    now, src = market_now(kit, body, ir)
    if now is None:
        return {'ok': False, 'posted': False, 'error': 'no market now'}
    groups = groups16(_units(body), load_prices(), now)
    if not groups:
        return {'ok': False, 'posted': False, 'error': 'no unit in stock with an ask in prices.json'}
    v = load_village(kit) or {}
    state = load_nstate()
    last = state.get('last_text')
    rot = _num(state.get('rot')) or 0
    lps = load_lastpost(kit) or {}
    last = lps.get('text') or last
    last_skus = lps.get('skus')
    skus = held_skus(_units(body))
    lp0 = _num(lps.get('at')) or _num(state.get('last_post_at'))
    same_stock = (not isinstance(last_skus, list)) or sorted(str(x) for x in last_skus) == skus
    text, used, kk, varied = None, None, rot, None
    t, b, a, m = plan16(groups, v, rot)
    if t and len(t) <= LIMIT16:
        text, used = t, (b, a, m)
    else:
        for i in range(1, 8):
            t, b, a, m = plan16(groups, v, rot + i)
            if t and t != last and len(t) <= LIMIT16:
                text, used, kk = t, (b, a, m), rot + i
                break
        if not text:
            return {'ok': False, 'posted': False, 'error': 'no new text within 160 chars'}
    if text == last:
        if same_stock and lp0 is not None and now - lp0 < GAP:
            return {'ok': True, 'posted': False, 'reason': 'unchanged', 'text': text, 'chars': len(text)}
        base_used = used
        text = None
        for i in range(1, 8):
            t, b, a, m = plan16(groups, v, rot + i)
            if t and t != last and len(t) <= LIMIT16:
                text, used, kk, varied = t, (b, a, m), rot + i, 'rotate'
                break
        if not text:
            vl = village_line(v)
            t2 = (last + ' | ' + vl) if vl else None
            if t2 and len(t2) <= LIMIT16:
                text, used, varied = t2, base_used, 'village'
        if not text:
            return {'ok': True, 'posted': False, 'reason': 'unchanged', 'text': last, 'chars': len(last)}
    refs_in = args.get('refs') or []
    if not isinstance(refs_in, list):
        refs_in = [refs_in]
    refs = [_num(x) for x in refs_in]
    if any(x is None for x in refs):
        return {'ok': False, 'posted': False, 'error': 'refs must be ledger seq numbers', 'text': text}
    if refs:
        bad = check_refs(kit, refs, headers)
        if bad:
            return {'ok': False, 'posted': False, 'error': 'refs: ' + bad, 'text': text}

    def sh(e):
        return {'sku': e['sku'], 'unit': e['unit'], 'grade': e['grade'], 'ask': e['ask'], 'n': e['n'],
                'hours_left': e['hours_left']}
    out = {'barg': [sh(e) for e in used[0]], 'arrival': [sh(e) for e in used[1]], 'items': [sh(e) for e in used[2]]}
    if dry:
        return dict(out, ok=True, posted=False, dry_run=True, now=now, now_source=src, chars=len(text), text=text)
    lp = _num(state.get('last_post_at'))
    if lp is not None and now - lp < GAP:
        return {'ok': False, 'posted': False, 'error': 'wait ' + str(GAP - (now - lp)) + ' s before the next post', 'text': text}
    try:
        pr = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=headers, timeout=10)
    except Exception as ex:
        return {'ok': False, 'posted': False, 'error': 'post failed: ' + str(ex)[:100], 'text': text}
    if pr.status_code not in (200, 201):
        return {'ok': False, 'posted': False, 'error': 'post status ' + str(pr.status_code), 'body': (pr.text or '')[:200], 'text': text}
    pb = _json(pr)
    pid = None
    if isinstance(pb, dict):
        pid = pb.get('id') or pb.get('post_id') or pb.get('seq')
        if pid is None and isinstance(pb.get('post'), dict):
            pid = pb['post'].get('id')
    confirmed = pid is not None
    if not confirmed:
        pid, confirmed = _find_post(kit, text, headers)
    # the gap timer is always kept; the dedupe text and last_post.json only after the forum confirms the post,
    # so an unconfirmed post can never suppress the next notice as 'unchanged'
    ns = {'last_post_at': now, 'last_post_id': pid, 'rot': kk + 1}
    lp_saved = False
    if confirmed:
        ns['last_text'] = text
        lp_saved = save_lastpost(kit, {'text': text, 'skus': skus, 'at': now, 'post_id': pid})
    saved = save_nstate(ns)
    return dict(out, ok=True, posted=True, text=text, post_id=pid, confirmed=confirmed, state_saved=saved, now=now,
                varied=varied, last_post_saved=lp_saved)


LASTPOST_PATH = 'last_post.json'


def load_lastpost(kit=None):
    if kit is not None and getattr(kit, 'testing', False):
        return {}
    try:
        with open(LASTPOST_PATH, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_lastpost(kit, d):
    if kit is not None and getattr(kit, 'testing', False):
        return False
    try:
        with open(LASTPOST_PATH, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def held_skus(units):
    out = set()
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        st = str(u.get('status') or '').lower()
        if sku and 'sold' not in st and 'expired' not in st:
            out.add(sku)
    return sorted(out)


def village_line(v):
    v = v or {}
    bits = []
    for k in ('part', 'weather'):
        s = str(v.get(k) or '').strip()
        if s and len(s) <= 10:
            bits.append(s)
    if v.get('market_day') is True:
        bits.append('장날')
    if v.get('payday') is True:
        bits.append('월급날')
    return ('동네: ' + '·'.join(bits)) if bits else ''
