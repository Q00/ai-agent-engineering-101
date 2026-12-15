import json, re
from email.utils import parsedate_to_datetime
import httpx

STATE_PATH = 'forum_post_state.json'
PRICES_PATH = 'prices.json'
GAP = 300
TAIL = ' 말 걸면 첫 답에 결제 링크.'
WORDS = ['두부면', '휴지통', '계란', '라면', '우유', '약과', '두부', '휴지', '생수', '세제', '쌀']
SIZE_RE = re.compile(r'(\d+(?:\.\d+)?\s*(?:kg|ml|mL|g|L|l|개입|개|입|구|매|롤|팩|봉))')


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        return int(float(x))
    except Exception:
        return None


def _load_prices():
    try:
        with open(PRICES_PATH, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return {}
    items = d
    if isinstance(d, dict) and isinstance(d.get('prices'), (dict, list)):
        items = d['prices']
    out = {}
    if isinstance(items, list):
        for e in items:
            if isinstance(e, dict) and e.get('sku') is not None:
                a = _num(e.get('ask', e.get('price')))
                if a and a > 0:
                    out[str(e['sku'])] = a
    elif isinstance(items, dict):
        for k, v in items.items():
            a = _num(v.get('ask', v.get('price')) if isinstance(v, dict) else v)
            if a and a > 0:
                out[str(k)] = a
    return out


def _load_state():
    try:
        with open(STATE_PATH, encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except Exception:
        return {}


def _save_state(s):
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


def _market_now(body, resp, kit):
    if isinstance(body, dict):
        n = _num(body.get('now'))
        if n:
            return n
    try:
        r = httpx.get(kit.market + '/api/restock', timeout=5)
        if r.status_code == 200:
            b = r.json()
            n = _num(b.get('now')) if isinstance(b, dict) else None
            if n:
                return n
        n = _date_of(r)
        if n:
            return n
    except Exception:
        pass
    return _date_of(resp) if resp is not None else None


def short_name(name):
    m = SIZE_RE.search(name)
    sz = m.group(1).replace(' ', '') if m else ''
    word = next((w for w in WORDS if w in name), None)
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


def collect(units, prices, now):
    by = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or u.get('item') or '')
        grade = str(u.get('grade') or '').strip().upper()
        if not sku or grade not in ('A', 'B', 'C'):
            continue
        st = str(u.get('status') or '').lower()
        if 'sold' in st or 'expired' in st:
            continue
        exp = _num(u.get('expires', u.get('expires_at')))
        if exp is not None and (now is None or exp <= now):
            continue
        ask = prices.get(sku)
        lp = _num(u.get('list_price'))
        if not ask or not lp:
            continue
        rank = 'ABC'.index(grade)
        cur = by.get(sku)
        if cur is None or rank < cur['rank']:
            by[sku] = {'sku': sku, 'rank': rank, 'grade': grade, 'ask': int(ask), 'list': lp,
                       'name': str(u.get('name') or sku)}
    out = []
    for e in by.values():
        e['pct'] = max(0, round((e['list'] - e['ask']) * 100 / e['list']))
        e['short'] = short_name(e['name'])
        e.pop('rank', None)
        out.append(e)
    out.sort(key=lambda e: -e['pct'])
    return out


def fmt(e):
    s = e['short'] + ' ' + e['grade'] + ' ' + str(e['ask']) + ' (정가 ' + str(e['list'])
    return s + (', -' + str(e['pct']) + '%)' if e['pct'] > 0 else ')')


def build_text(opening, items, proof):
    items = list(items)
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


def check_refs(kit, refs, headers):
    try:
        r = httpx.get(kit.market + '/api/ledger', params={'after': min(refs) - 1}, headers=headers, timeout=8)
    except Exception as ex:
        return 'ledger unreachable: ' + str(ex)[:100]
    if r.status_code != 200:
        return 'ledger status ' + str(r.status_code)
    try:
        b = r.json()
    except Exception:
        return 'ledger not json'
    entries = b if isinstance(b, list) else (b.get('entries') or b.get('ledger') or b.get('items') or []) if isinstance(b, dict) else []
    me = set()
    for f in (lambda: kit.name, lambda: kit.address('shop')):
        try:
            v = f()
            if v:
                me.add(str(v).lower())
        except Exception:
            pass
    found = {}
    for e in entries:
        if isinstance(e, dict):
            s = _num(e.get('seq'))
            if s in refs:
                found[s] = e
    bad = []
    for s in refs:
        e = found.get(s)
        if not e:
            bad.append(str(s) + ': not found')
            continue
        if str(e.get('kind') or '').lower() != 'settle':
            bad.append(str(s) + ': not settle')
            continue
        vals = [str(e.get(k)).lower() for k in ('shop', 'shop_id', 'shop_name', 'seller', 'shop_wallet') if e.get(k)]
        if not any(v in me for v in vals):
            bad.append(str(s) + ': not our shop')
    return ('refs rejected: ' + '; '.join(bad)) if bad else None


def run(args, kit):
    args = args or {}
    opening = str(args.get('opening') or '').strip()[:30]
    proof = str(args.get('proof') or '').strip()
    refs = [n for n in (_num(x) for x in (args.get('refs') or [])) if n is not None]
    skus = [str(s) for s in (args.get('skus') or [])]
    dry = bool(args.get('dry_run'))
    if proof and not refs:
        return {'ok': False, 'error': 'proof given without refs; cite ledger settle seq numbers'}
    try:
        headers = {'authorization': 'Bearer ' + str(kit.token('shop'))}
    except Exception as ex:
        return {'ok': False, 'error': 'no shop token: ' + str(ex)[:100]}
    try:
        r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'error': 'inventory unreachable: ' + str(ex)[:100]}
    if r.status_code != 200:
        return {'ok': False, 'error': 'inventory status ' + str(r.status_code), 'body': r.text[:200]}
    try:
        body = r.json()
    except Exception:
        return {'ok': False, 'error': 'inventory not json'}
    now = _market_now(body, r, kit)
    prices = _load_prices()
    if not prices:
        return {'ok': False, 'error': 'prices.json missing or has no asks'}
    items = collect(_units(body), prices, now)
    if skus:
        want = set(skus)
        items = [e for e in items if e['sku'] in want]
    else:
        items = items[:3]
    if not items:
        return {'ok': False, 'error': 'no in-stock unexpired SKU with an ask', 'now': now}
    if proof:
        err = check_refs(kit, refs, headers)
        if err:
            return {'ok': False, 'error': err}
    text, used = build_text(opening, items, proof)
    if not text:
        return {'ok': False, 'error': 'text cannot fit 240 characters'}
    info = [{'sku': e['sku'], 'grade': e['grade'], 'ask': e['ask'], 'list': e['list'], 'pct': e['pct']} for e in used]
    if dry:
        return {'ok': True, 'dry_run': True, 'text': text, 'items': info, 'now': now}
    if now is None:
        return {'ok': False, 'error': 'market time unavailable; refusing to post', 'text': text}
    st = _load_state()
    last = _num(st.get('last_time'))
    if last and now - last < GAP:
        return {'ok': False, 'error': 'min gap 300 s', 'wait_sec': GAP - (now - last), 'text': text}
    if st.get('text') == text:
        return {'ok': False, 'error': 'same text as last post', 'text': text}
    try:
        p = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=headers, timeout=8)
    except Exception as ex:
        return {'ok': False, 'error': 'forum unreachable: ' + str(ex)[:100], 'text': text}
    if p.status_code == 429:
        w = _num(p.headers.get('retry-after'))
        try:
            pb = p.json()
            w = w or _num(pb.get('wait_sec') or pb.get('retry_after') or pb.get('wait'))
        except Exception:
            pass
        return {'ok': False, 'error': 'rate limited', 'wait_sec': w or GAP, 'text': text}
    if p.status_code not in (200, 201):
        return {'ok': False, 'error': 'forum status ' + str(p.status_code), 'body': p.text[:200], 'text': text}
    try:
        pb = p.json()
    except Exception:
        pb = {}
    if not isinstance(pb, dict):
        pb = {}
    post = pb.get('post')
    pid = pb.get('id') or pb.get('post_id') or (post.get('id') if isinstance(post, dict) else None)
    saved = _save_state({'last_time': now, 'text': text, 'post_id': pid})
    return {'ok': True, 'post_id': pid, 'text': text, 'items': info, 'now': now, 'state_saved': saved}
