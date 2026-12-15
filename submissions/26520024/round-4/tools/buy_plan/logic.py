import json, os, time, unicodedata
from email.utils import parsedate_to_datetime
import httpx

STAPLES = ['라면','두부','우유','계란','김치','쌀','콩나물','휴지','세제','빵','물','햇반','참치','간장','된장']

def _num(x):
    try:
        return float(x)
    except Exception:
        return None

def _norm(s):
    return ''.join(unicodedata.normalize('NFC', str(s or '')).split())

def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None

def _get(c, url, headers=None):
    try:
        r = c.get(url, headers=headers or {}, timeout=10)
        if r.status_code != 200:
            return None, r.headers.get('date'), 'HTTP %s %s' % (r.status_code, url)
        return r.json(), r.headers.get('date'), None
    except Exception as e:
        return None, None, '%s %s' % (type(e).__name__, url)

def fetch_all(kit):
    out, errs, date = {}, [], None
    base = kit.market.rstrip('/')
    paths = {'catalog': '/api/catalog', 'ledger': '/api/ledger?after=-2000', 'shops': '/api/shops',
             'supply': '/api/supply-prices', 'restock': '/api/restock', 'inventory': '/api/inventory'}
    try:
        tok = kit.token('shop')
    except Exception:
        tok = None
    with httpx.Client() as c:
        for k, p in paths.items():
            h = {'authorization': 'Bearer ' + tok} if (k == 'inventory' and tok) else None
            body, d, err = _get(c, base + p, h)
            out[k] = body
            date = date or d
            if err:
                errs.append(err)
    out['date'] = date
    out['errors'] = errs
    return out

def _list(body, keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                return [dict(sku=kk, **vv) if isinstance(vv, dict) else {'sku': kk, 'value': vv} for kk, vv in v.items()]
    return []

def _sku(e):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    for v in (d.get('sku'), d.get('item'), e.get('item'), e.get('sku'), e.get('id')):
        if isinstance(v, str) and v:
            return v
    return None

def _ts(e):
    for k in ('ts', 'time', 'at', 'created_at'):
        v = _num(e.get(k))
        if v is not None:
            return v
    return None

def _units(x):
    out = []
    if isinstance(x, str):
        out.append(x)
    elif isinstance(x, list):
        for i in x:
            out += _units(i.get('unit') or i.get('id') if isinstance(i, dict) else i)
    return out

def _shopname(e):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    for src in (e, d):
        for k in ('shop', 'shop_name', 'seller'):
            if isinstance(src.get(k), str):
                return src[k]
    return None

def _coerce_unmet(u):
    res = {}
    if isinstance(u, dict):
        src = u.get('unmet') if isinstance(u.get('unmet'), (dict, list)) else u
        if isinstance(src, dict):
            for k, v in src.items():
                n = _num(v.get('count') if isinstance(v, dict) else v)
                if n:
                    res[k] = n
            return res
        u = src
    if isinstance(u, list):
        for i in u:
            if isinstance(i, dict) and isinstance(i.get('sku'), str):
                res[i['sku']] = res.get(i['sku'], 0) + ((_num(i.get('count')) or 1))
    return res

def _held_skus_of_shop(s):
    skus = set()
    for k in ('skus', 'stock', 'items', 'inventory', 'units'):
        v = s.get(k)
        if isinstance(v, dict):
            skus |= {kk for kk in v if isinstance(kk, str)}
        elif isinstance(v, list):
            for i in v:
                if isinstance(i, str):
                    skus.add(i)
                elif isinstance(i, dict) and _sku(i):
                    skus.add(_sku(i))
    return skus

def _surge(v):
    if isinstance(v, dict):
        if v.get('surge') is True:
            return True
        st = str(v.get('status') or v.get('flag') or '').lower()
        return 'surge' in st
    return False

def _sprice(v):
    if isinstance(v, dict):
        for k in ('price', 'cost', 'unit_price', 'value'):
            n = _num(v.get(k))
            if n:
                return n
        return None
    return _num(v)

def qty_rule(mkt, ours, shelf):
    q = 2 + min(4, int(mkt) // 3) + (2 if ours > 0 else 0)
    q = min(q, 8)
    if shelf is not None:
        if shelf <= 96:
            q = min(q, 2)
        elif shelf < 168:
            q = min(q, 3)
        else:
            q = min(q, 4)
    return q

def run(args, kit):
    args = args or {}
    try:
        budget = int(args.get('budget') or 200000)
    except Exception:
        budget = 200000
    words = args.get('words') if isinstance(args.get('words'), list) else STAPLES
    src = fetch_all(kit)
    errs = list(src.get('errors') or [])
    catalog = _list(src.get('catalog'), ['catalog', 'items', 'skus'])
    if not catalog:
        return {'ok': False, 'error': 'empty or missing catalog', 'errors': errs[:5]}
    led = src.get('ledger')
    entries = _list(led, ['entries', 'ledger'])
    now = None
    for b in (led, src.get('restock')):
        if isinstance(b, dict) and _num(b.get('now')):
            now = _num(b.get('now')); break
    if now is None and src.get('date'):
        try:
            now = parsedate_to_datetime(src['date']).timestamp()
        except Exception:
            pass
    if now is None:
        return {'ok': False, 'error': 'no market time', 'errors': errs[:5]}
    me = _norm(kit.name)
    our_units, last_lot = set(), {}
    for e in entries:
        if isinstance(e, dict) and e.get('kind', e.get('type')) == 'supply' and _norm(_shopname(e)) == me:
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            for k in ('unit', 'units', 'unit_ids', 'ids'):
                our_units |= set(_units(d.get(k))) | set(_units(e.get(k)))
            s, t = _sku(e), _ts(e)
            if s and t is not None:
                last_lot[s] = max(last_lot.get(s, 0), t)
    mkt, ours, last_sale, last_our_sale = {}, {}, {}, {}
    ever_sold = set()
    for e in entries:
        if not isinstance(e, dict) or e.get('kind', e.get('type')) != 'settle':
            continue
        s, t = _sku(e), _ts(e)
        if not s:
            continue
        ever_sold.add(s)
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        u = d.get('unit') or e.get('unit')
        mine = isinstance(u, str) and u in our_units
        if t is not None:
            last_sale[s] = max(last_sale.get(s, 0), t)
            if mine:
                last_our_sale[s] = max(last_our_sale.get(s, 0), t)
        if t is not None and now - 7200 <= t <= now + 300:
            mkt[s] = mkt.get(s, 0) + 1
            if mine:
                ours[s] = ours.get(s, 0) + 1
    others = {}
    for s in _list(src.get('shops'), ['shops', 'items']):
        if isinstance(s, dict) and _norm(s.get('name') or s.get('shop')) != me:
            for k in _held_skus_of_shop(s):
                others[k] = others.get(k, 0) + 1
    sp_body = src.get('supply')
    sp = {}
    if isinstance(sp_body, dict):
        inner = sp_body.get('prices') if isinstance(sp_body.get('prices'), dict) else sp_body
        sp = {k: v for k, v in inner.items() if isinstance(k, str) and k.startswith('G')}
    for i in _list(sp_body, ['items', 'skus']) if not sp else []:
        if isinstance(i, dict) and _sku(i):
            sp[_sku(i)] = i
    held = {}
    for u in _list(src.get('inventory'), ['units', 'inventory', 'items']):
        if isinstance(u, dict) and _sku(u):
            held[_sku(u)] = held.get(_sku(u), 0) + 1
    unmet = _coerce_unmet(load_json('unmet.json'))
    rows, excluded = [], {'herd': 0, 'surge': 0, 'pricey_unsold': 0}
    for c in catalog:
        if not isinstance(c, dict):
            continue
        sid = _sku(c)
        if not sid:
            continue
        name = str(c.get('name') or '')
        cat = str(c.get('category') or '')
        lp = _num(c.get('list_price')) or 0
        shelf = _num(c.get('shelf_hours'))
        if others.get(sid, 0) > 2:
            excluded['herd'] += 1; continue
        if _surge(sp.get(sid)):
            excluded['surge'] += 1; continue
        if lp > 15000 and sid not in ever_sold:
            excluded['pricey_unsold'] += 1; continue
        m, o, un = mkt.get(sid, 0), ours.get(sid, 0), (unmet.get(sid) or 0)
        word = any(w and (w in name or w in cat) for w in words)
        score = 3 * m + 5 * o + un + (1 if word else 0)
        if score <= 0:
            continue
        target = qty_rule(m, o, shelf)
        h = held.get(sid, 0)
        if h > 0:
            if sid in last_lot:
                sold_since = last_sale.get(sid, 0) > last_lot[sid]
            else:
                sold_since = o > 0
            q = max(0, target - h) if sold_since else 0
        else:
            q = target
        if q <= 0:
            continue
        price = _sprice(sp.get(sid)) or (lp * 0.6 if lp else 0)
        rows.append({'sku': sid, 'name': name[:14], 'qty': q, 'score': score, 'mkt': m, 'ours': o,
                     'held': h, 'shelf_hours': shelf, 'est_price': int(price)})
    rows.sort(key=lambda r: (-r['score'], r['est_price']))
    plan, spent = [], 0
    for r in rows:
        p = r['est_price']
        q = r['qty'] if p <= 0 else min(r['qty'], int((budget - spent) // p))
        if q <= 0:
            continue
        r['qty'] = q
        spent += q * p
        plan.append(r)
    out = {'made_at': int(now), 'budget': budget, 'est_cost': int(spent), 'plan': plan}
    write_err = None
    try:
        with open('plan.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
        hist = load_json('plan_history.json')
        hist = hist if isinstance(hist, list) else []
        hist = (hist + [{'made_at': int(now), 'plan': [[r['sku'], r['qty']] for r in plan]}])[-50:]
        with open('plan_history.json', 'w', encoding='utf-8') as f:
            json.dump(hist, f, ensure_ascii=False)
    except Exception as e:
        write_err = str(e)[:150]
    res = {'ok': write_err is None, 'made_at': int(now), 'skus': len(plan), 'est_cost': int(spent),
           'budget': budget, 'excluded': excluded,
           'top': ['%s %s x%d s%d m%d o%d' % (r['sku'], r['name'], r['qty'], r['score'], r['mkt'], r['ours']) for r in plan[:12]]}
    if write_err:
        res['error'] = write_err
    if errs:
        res['errors'] = errs[:3]
    s = json.dumps(res, ensure_ascii=False)
    while len(s) > 1450 and res['top']:
        res['top'].pop(); s = json.dumps(res, ensure_ascii=False)
    return res
