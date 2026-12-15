import json, re
from email.utils import parsedate_to_datetime
import httpx

STATE_PATH = 'forum_state.json'
PRICES_PATH = 'prices.json'
GAP = 300
MIN_LEFT = 6 * 3600
MIN_ASK = 1500
TAIL = ' 말 걸면 첫 답에 결제 링크.'
ALLOW = {'G3c4127d8': '햅쌀', 'G2b27288a': '현미', 'G31c40343': '멸치', 'Ga6acb15a': '김', 'G00c60e91': '커피',
         'G02345ec1': '하루견과', 'G512d2147': '토장', 'G159be1f8': '취나물', 'Gf79a566a': '배', 'G08f8a849': '쌀 5kg'}
FOOD_WORDS = ['food', 'grocery', 'fresh', 'dairy', 'meat', 'produce', 'bakery', 'beverage', 'drink',
              '식품', '신선', '채소', '야채', '과일', '정육', '고기', '수산', '해산', '유제품', '우유', '김치',
              '반찬', '빵', '음료', '간식', '과자', '두부', '계란', '나물', '떡', '면', '쌀', '곡물', '냉장', '냉동', '건어물', '커피', '견과', '장류']
FOOD_FIELDS = ('shelf_life', 'shelf_life_hours', 'shelf_life_h', 'perishable', 'shelf_hours')


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        return int(float(x))
    except Exception:
        return None


def _is_clr(v):
    if not isinstance(v, dict):
        return False
    for k in ('clr', 'clearance', 'is_clearance'):
        if v.get(k) not in (None, False, 0, ''):
            return True
    for k in ('tag', 'note', 'kind', 'mode', 'flag'):
        if 'CLR' in str(v.get(k) or '').upper():
            return True
    return False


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
            a = _num(v.get('ask', v.get('price')) if isinstance(v, dict) else v)
            if a and a > 0:
                m[str(uid)] = {'ask': a, 'clr': _is_clr(v)}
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
    try:
        n = int(parsedate_to_datetime(inv_resp.headers.get('date')).timestamp())
        return n, 'date'
    except Exception:
        return None, None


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


def full_name(name, sku):
    n = re.sub(r'\s+', ' ', str(name or '')).strip()
    return n or ALLOW.get(sku, sku)


def collect(units, prices, now):
    by = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        uid = str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        if sku not in ALLOW or not uid:
            continue
        grade = str(u.get('grade') or '').strip().upper()
        if grade not in ('A', 'B', 'C'):
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st or 'reserved' in st:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if exp is None:
            if is_food(u):
                continue
        elif now is None or exp - now < MIN_LEFT:
            continue
        p = (prices.get(sku) or {}).get(uid)
        if not isinstance(p, dict) or p.get('clr'):
            continue
        ask = _num(p.get('ask'))
        lp = _num(u.get('list_price'))
        if not ask or ask < MIN_ASK or not lp:
            continue
        cur = by.get(sku)
        if cur is None or ask < cur['ask']:
            by[sku] = {'sku': sku, 'unit': uid, 'grade': grade, 'ask': ask, 'list': lp,
                       'name': full_name(u.get('name'), sku)}
    out = []
    for e in by.values():
        e['pct'] = max(0, round((e['list'] - e['ask']) * 100 / e['list']))
        out.append(e)
    out.sort(key=lambda e: -e['pct'])
    return out


def fmt(e):
    s = e['name'] + ' ' + e['grade'] + ' ' + str(e['ask']) + ' (정가 ' + str(e['list'])
    return s + (', -' + str(e['pct']) + '%)' if e['pct'] > 0 else ')')


def build_text(items):
    items = [e for e in items if e.get('sku') in ALLOW]
    while items:
        t = ' / '.join(fmt(e) for e in items) + TAIL
        if len(t) < 240:
            return t, items
        items = items[:-1]
    return None, []


def run(args, kit):
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return {'ok': False, 'error': 'no shop token: ' + str(ex)[:80]}
    try:
        ir = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'error': 'inventory unreachable: ' + str(ex)[:100]}
    if ir.status_code != 200:
        return {'ok': False, 'error': 'inventory status ' + str(ir.status_code), 'body': (ir.text or '')[:200]}
    body = _json(ir)
    now, src = market_now(kit, body, ir)
    if now is None:
        return {'ok': False, 'error': 'no market now'}
    items = collect(_units(body), load_prices(), now)
    text, used = build_text(items)
    if not text:
        return {'ok': True, 'posted': False, 'reason': 'no allowlisted unit qualifies', 'now': now}
    short = [{'sku': e['sku'], 'unit': e['unit'], 'grade': e['grade'], 'ask': e['ask'], 'list': e['list']} for e in used]
    state = load_state()
    last = _num(state.get('last_post_at'))
    if last is not None and now - last < GAP:
        return {'ok': False, 'posted': False, 'error': 'wait ' + str(GAP - (now - last)) + ' s before the next post', 'text': text}
    if text == state.get('last_text'):
        return {'ok': False, 'posted': False, 'error': 'same text as the last post; not reposted', 'text': text}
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
    saved = save_state({'last_post_at': now, 'last_text': text, 'last_post_id': pid})
    return {'ok': True, 'posted': True, 'post_id': pid, 'state_saved': saved, 'now': now,
            'now_source': src, 'chars': len(text), 'text': text, 'items': short}
