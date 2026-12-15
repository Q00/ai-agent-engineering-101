import json, re
from email.utils import parsedate_to_datetime
import httpx

STATE_PATH = 'forum_last.json'
PRICES_PATH = 'prices.json'
GAP = 300
MIN_LEFT = 3600
MIN_HOURS = 24
MIN_ASK = 2000
MAX_ITEMS = 6
BAN = ('휴지통', '우유')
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
    return SHORT_HEAD + ' / '.join(e['short'] + ' ' + e['grade'] + '등급 ' + '{:,}'.format(e['ask'])
                                   + ' (정가 ' + '{:,}'.format(e['list']) + ', 약 ' + str(e['hours']) + '시간)'
                                   for e in shorts)


def add_short(text, shorts):
    s = list(shorts)[:2]
    while s:
        t = text + ' ' + short_line(s)
        if len(t) <= 240:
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
        if len(t) <= 240:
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
        if not food:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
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
                     'name': name, 'short': short_name(name), 'hours_left': None if hl is None else round(hl, 1),
                     'age_min': age})
    return rows


def _one_per_sku(rows):
    by = {}
    for r in rows:
        c = by.get(r['sku'])
        if c is None or r['ask'] < c['ask']:
            by[r['sku']] = r
    return [by[k] for k in sorted(by)]


def _main_s(e):
    s = e['short'] + ' ' + e['grade'] + '등급 ' + '{:,}'.format(e['ask'])
    return s + (' (정가 ' + '{:,}'.format(e['list']) + ')' if e['list'] else '')


def _barg_s(e):
    s = '알뜰코너: ' + e['short'] + ' ' + e['grade'] + '등급 ' + '{:,}'.format(e['ask'])
    h = e['hours_left']
    if h is None:
        return s
    return s + (' (약 ' + str(int(h)) + '시간)' if h < LONG_H else ' (약 ' + str(int(h // 24)) + '일)')


def compose(op, arr, unm, main, barg):
    parts = [op] if op else []
    if arr:
        parts.append('입고 소식: ' + ' / '.join(e['short'] + ' ' + e['grade'] + '등급 ' + '{:,}'.format(e['ask']) for e in arr))
    parts.extend(unm)
    if main:
        parts.append(' / '.join(_main_s(e) for e in main))
    if barg:
        parts.append(_barg_s(barg[0]))
    parts.append(TAIL2)
    return ' '.join(parts)


def fit(op, arr, unm, main, barg):
    arr, unm, main, barg = list(arr), list(unm), list(main), list(barg)
    while True:
        t = compose(op, arr, unm, main, barg)
        if len(t) <= 240:
            return t, main, arr
        if len(main) > 2:
            main.pop()
        elif barg:
            barg = []
        elif len(arr) > 1:
            arr.pop()
        elif unm:
            unm = []
        elif arr:
            arr = []
        elif len(main) > 1:
            main.pop()
        else:
            return None, [], []


def plan_notice(rows, words, sales, v, rot, oidx, shift):
    arr = sorted([r for r in rows if r['age_min'] is not None and r['age_min'] < ARRIVAL_MIN
                  and r['hours_left'] is not None and r['hours_left'] >= MIN_HOURS], key=lambda r: r['age_min'])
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
    shelf = _one_per_sku([r for r in rows if r['grade'] in ('A', 'B') and r['sku'] not in arr_sku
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
    bc = _one_per_sku([r for r in rows if r['grade'] == 'C' or (r['hours_left'] is not None and r['hours_left'] < LONG_H)])
    bc = [r for r in bc if r['sku'] not in {e['sku'] for e in main} | arr_sku]
    barg = [bc[(rot + shift) % len(bc)]] if bc else []
    pre = '장날! ' if v.get('market_day') is True else ('월급날! ' if v.get('payday') is True else '')
    op = pre + OPEN2[(oidx + shift) % len(OPEN2)]
    return fit(op, arr, unm, main, barg)


def _v8_notice(args, kit):
    # superseded by the v11 run() below; never dispatched (kept only for plan_notice helpers' history)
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
        return {'ok': False, 'posted': False, 'error': 'no new text within 240 chars'}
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


# ---- v11: stock notice built only from live inventory and prices.json ----
RES_PATH = 'reservations.json'
MIN_ASK2 = 2000
MIN_HOURS2 = 24
MAX_ITEMS2 = 6
PROVEN = ['G08f8a849', 'G2b27288a', 'Gf79a566a', 'Ga6acb15a', 'G00c60e91', 'G02345ec1']
HEAD2 = '정직한 Daintlab마트 재고:'
TAIL3 = ' 문의 주시면 결제서 드립니다.'
SCARCE = ('마감', '임박', '서두르', '한정', '품절', '마지막', '얼마 안', '곧 떨어', '선착순')


def load_reservations():
    try:
        with open(RES_PATH, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return {}
    if isinstance(d, dict) and isinstance(d.get('reservations'), (dict, list)):
        d = d['reservations']
    out = {}
    rows = d.items() if isinstance(d, dict) else enumerate(d if isinstance(d, list) else [])
    for k, v in rows:
        if isinstance(v, dict):
            u = str(v.get('unit') or (k if isinstance(k, str) else '') or '')
            exp = _num(v.get('expires', v.get('expiry', v.get('exp'))))
        else:
            u, exp = (str(k) if isinstance(k, str) else ''), None
        if u:
            out[u] = exp
    return out


def reserved(uid, res, now):
    if uid not in res:
        return False
    exp = res[uid]
    return exp is None or now is None or exp > now


def clean_name(name):
    n = re.sub(r'\[[^\]]*\]', ' ', str(name or ''))
    n = ' '.join(n.split())
    return n[:20].strip()


def unit_ok(u, prices, now, res):
    if not isinstance(u, dict):
        return None
    sku = str(u.get('sku') or u.get('item') or '')
    uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
    if not sku or not uid:
        return None
    st = str(u.get('status') or '').lower()
    if 'sold' in st or 'expired' in st:
        return None
    if reserved(uid, res, now):
        return None
    raw = str(u.get('name') or '').strip()
    name = clean_name(raw)
    if not name or raw == sku:
        return None
    if any(b in raw for b in BAN):
        return None
    p = (prices.get(sku) or {}).get(uid)
    if not isinstance(p, dict):
        return None
    ask = _num(p.get('ask'))
    if not ask or ask < MIN_ASK2:
        return None
    grade = pick_grade(u, p)
    if grade not in ('A', 'B', 'C'):
        return None
    exp = _num(u.get('expires', u.get('expires_at')))
    hl = None
    if exp is not None:
        if now is None:
            return None
        hl = (exp - now) / 3600.0
        if hl < MIN_HOURS2:
            return None
    lp = _num(u.get('list_price'))
    if not lp:
        return None
    pct = max(0, round((lp - ask) * 100 / lp))
    return {'sku': sku, 'unit': uid, 'name': name, 'grade': grade, 'ask': int(ask), 'list': lp, 'pct': pct,
            'hours_left': None if hl is None else round(hl, 1)}


def candidates(units, prices, now, res):
    by = {}
    for u in units:
        e = unit_ok(u, prices, now, res)
        if not e:
            continue
        c = by.get(e['sku'])
        if c is None or (GRADE_ORDER[e['grade']], e['ask']) < (GRADE_ORDER[c['grade']], c['ask']):
            by[e['sku']] = e
    out = list(by.values())
    out.sort(key=lambda e: (e['grade'] == 'C', e['sku'] not in PROVEN,
                            PROVEN.index(e['sku']) if e['sku'] in PROVEN else 0, GRADE_ORDER[e['grade']], -e['pct'], e['sku']))
    return out[:MAX_ITEMS2]


def line2(e):
    return (e['name'] + ' ' + e['grade'] + ' ' + '{:,}'.format(e['ask']) + ' (정가 ' + '{:,}'.format(e['list'])
            + ', -' + str(e['pct']) + '%)')


def build2(items):
    items = list(items)
    while items:
        t = HEAD2 + ' ' + ' / '.join(line2(e) for e in items) + TAIL3
        if len(t) <= 240 and not any(w in t for w in SCARCE):
            return t, items
        items.pop()
    return None, []


def verify(items, units, prices, now, res):
    for e in items:
        ok = False
        for u in units:
            c = unit_ok(u, prices, now, res)
            if c and c['sku'] == e['sku'] and c['ask'] == e['ask'] and c['grade'] == e['grade']:
                ok = True
                break
        if not ok:
            return e['sku'] + ': no unreserved unit at ' + str(e['ask']) + ' ' + e['grade'] + ' matching prices.json'
    return None


def _inv(kit, headers):
    try:
        ir = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return None, None, 'inventory unreachable: ' + str(ex)[:100]
    if ir.status_code != 200:
        return None, ir, 'inventory status ' + str(ir.status_code)
    return _json(ir), ir, None


def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry_run'))
    fail = {'ok': False, 'posted': False, 'post_id': None, 'items': []}
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return dict(fail, reason='no shop token: ' + str(ex)[:80])
    body, ir, err = _inv(kit, headers)
    if err:
        return dict(fail, reason=err)
    now, src = market_now(kit, body, ir)
    if now is None:
        return dict(fail, reason='no market now')
    items = candidates(_units(body), load_prices(), now, load_reservations())
    if not items:
        return dict(fail, reason='no unit with grade, ask >= 2000 and 24 h+ left (or no expiry)')
    text, used = build2(items)
    if not text:
        return dict(fail, reason='text over 240 chars')
    out_items = [{'sku': e['sku'], 'name': e['name'], 'grade': e['grade'], 'ask': e['ask']} for e in used]
    state = load_state()
    lp = _num(state.get('last_post_at'))
    if not dry and lp is not None and now - lp < GAP:
        return dict(fail, reason='wait ' + str(GAP - (now - lp)) + ' s before the next post', text=text, items=out_items)
    if not dry and text == state.get('last_text'):
        return dict(fail, reason='same text as the last post; not reposted', text=text, items=out_items)
    body2, _, err = _inv(kit, headers)
    if err:
        return dict(fail, reason='re-verify: ' + err, text=text, items=out_items)
    bad = verify(used, _units(body2), load_prices(), now, load_reservations())
    if bad:
        return dict(fail, reason='re-verify: ' + bad, text=text, items=out_items)
    if dry:
        return {'ok': True, 'posted': False, 'post_id': None, 'dry_run': True, 'now': now, 'now_source': src,
                'chars': len(text), 'text': text, 'items': out_items}
    try:
        pr = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=headers, timeout=10)
    except Exception as ex:
        return dict(fail, reason='post failed: ' + str(ex)[:100], text=text, items=out_items)
    if pr.status_code not in (200, 201):
        return dict(fail, reason='post status ' + str(pr.status_code), body=(pr.text or '')[:200], text=text, items=out_items)
    pb = _json(pr)
    pid = None
    if isinstance(pb, dict):
        pid = pb.get('id') or pb.get('post_id') or pb.get('seq')
        if pid is None and isinstance(pb.get('post'), dict):
            pid = pb['post'].get('id')
    if pid is None:
        pid, _ = _find_post(kit, text, headers)
    save_state({'last_post_at': now, 'last_text': text, 'last_post_id': pid})
    return {'ok': True, 'posted': True, 'post_id': pid, 'now': now, 'text': text, 'items': out_items}
