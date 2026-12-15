import json, os, httpx
from email.utils import parsedate_to_datetime

WORDS = ['계란','김치','쌀','두부','우유','채소','과일','사과','배','부추','시금치','콩나물','양파','감자','고구마','생선','생수','라면','반찬','나물','귤','고기']
STATIC_HERD = {'G00b8acf0', 'G0132317a', 'G13e9d565', 'G0011e806'}
_DATE = {}

def _get(kit, path, token=None):
    h = {'authorization': 'Bearer ' + token} if token else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=8)
    if r.headers.get('date'):
        try:
            _DATE['now'] = int(parsedate_to_datetime(r.headers['date']).timestamp())
        except Exception:
            pass
    if r.status_code != 200:
        raise RuntimeError('GET %s -> %s %s' % (path, r.status_code, r.text[:150]))
    return r.json()

def load_catalog(kit): return _get(kit, '/api/catalog')
def load_ledger(kit): return _get(kit, '/api/ledger?after=-600')
def load_shops(kit): return _get(kit, '/api/shops')
def load_surge(kit): return _get(kit, '/api/supply-prices')
def load_inventory(kit): return _get(kit, '/api/inventory', kit.token('shop'))
def load_restock(kit): return _get(kit, '/api/restock')

def _read_json(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def load_unmet(kit): return _read_json('unmet.json', [])
def load_history(kit): return _read_json('plan_history.json', [])

def save_plan(plan):
    with open('plan.json', 'w', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)

def _list(body, keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            if isinstance(body.get(k), list):
                return body[k]
    return []

def _num(x, d=0):
    try:
        return float(x)
    except Exception:
        return d

def _sku_of(e):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    return d.get('sku') or d.get('item') or e.get('item') or e.get('sku')

def _shop_of(e):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    return d.get('shop') or d.get('shop_id') or e.get('shop') or e.get('shop_id')

def _ts(e):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    return _num(e.get('ts', e.get('at', d.get('ts'))), None)

def _shop_skus(s):
    st = s.get('stock') or s.get('inventory') or s.get('items') or {}
    out = set()
    if isinstance(st, dict):
        for k, v in st.items():
            n = v.get('count', v.get('qty', 1)) if isinstance(v, dict) else v
            if _num(n) > 0:
                out.add(k)
    elif isinstance(st, list):
        for it in st:
            if isinstance(it, dict):
                k = it.get('sku') or it.get('item')
                if k and _num(it.get('count', it.get('qty', it.get('units', 1)))) > 0:
                    out.add(k)
            elif isinstance(it, str):
                out.add(it)
    return out

def _surge_set(body):
    out = set()
    src = body.get('surge') if isinstance(body, dict) and 'surge' in body else body
    if isinstance(src, dict) and not isinstance(body, list) and src is body:
        for k, v in src.items():
            if isinstance(v, dict) and v.get('surge'):
                out.add(k)
        src = _list(body, ['items', 'prices'])
    if isinstance(src, list):
        for el in src:
            if isinstance(el, str):
                out.add(el)
            elif isinstance(el, dict):
                k = el.get('sku') or el.get('item')
                if k and el.get('surge', True):
                    out.add(k)
    return out

def run(args, kit):
    args = args or {}
    warnings = []
    try:
        budget = int(args.get('budget') or 200000)
        words = args.get('words') or WORDS
        catalog = [c for c in _list(load_catalog(kit), ['items', 'catalog', 'skus']) if isinstance(c, dict) and c.get('sku')]
        if not catalog:
            return {'ok': False, 'error': 'empty catalog'}
        lbody = load_ledger(kit)
        now = lbody.get('now') if isinstance(lbody, dict) else None
        if now is None:
            try:
                rb = load_restock(kit)
                now = rb.get('now') if isinstance(rb, dict) else None
            except Exception as ex:
                warnings.append('restock: %s' % ex)
        if now is None:
            now = _DATE.get('now')
        if now is None:
            return {'ok': False, 'error': 'no market time (ledger/restock now, Date header)'}
        now = int(_num(now))
        try:
            inv = load_inventory(kit)
        except Exception as ex:
            inv = {}
            warnings.append('inventory: %s' % ex)
        me = {str(kit.name)}
        if isinstance(inv, dict):
            for k in ('shop_id', 'id', 'name', 'shop'):
                if isinstance(inv.get(k), (str, int)):
                    me.add(str(inv[k]))
            if isinstance(inv.get('shop'), dict):
                for k in ('id', 'name', 'shop_id'):
                    if inv['shop'].get(k):
                        me.add(str(inv['shop'][k]))
        held = {}
        for u in _list(inv, ['units', 'items', 'inventory', 'stock']):
            if isinstance(u, dict) and not u.get('sold') and u.get('status', 'stock') in ('stock', 'in_stock', 'available', 'listed'):
                k = u.get('sku') or u.get('item')
                if k:
                    held[k] = held.get(k, 0) + 1
        entries = [e for e in _list(lbody, ['entries', 'ledger', 'items', 'events']) if isinstance(e, dict)]
        settles = [e for e in entries if (e.get('kind') or e.get('type') or e.get('event')) == 'settle']
        sold, ours = {}, []
        for e in settles:
            k, t = _sku_of(e), _ts(e)
            if not k:
                continue
            if str(_shop_of(e)) in me:
                ours.append((k, t))
            if t is not None and t >= now - 7200:
                sold[k] = sold.get(k, 0) + 1
        stockers = {}
        for s in _list(load_shops(kit), ['shops', 'items']):
            if not isinstance(s, dict):
                continue
            if str(s.get('id') or s.get('shop_id') or '') in me or str(s.get('name') or '') in me:
                continue
            for k in _shop_skus(s):
                stockers[k] = stockers.get(k, 0) + 1
        try:
            surge = _surge_set(load_surge(kit))
        except Exception as ex:
            return {'ok': False, 'error': 'surge list unavailable, not planning blind: %s' % ex}
        askers = {}
        for u in load_unmet(kit) or []:
            if isinstance(u, dict) and (u.get('sku') or u.get('item')):
                askers.setdefault(u.get('sku') or u.get('item'), set()).add(str(u.get('customer') or u.get('claimed_from') or u.get('context_id') or id(u)))
        lots = {}
        for h in load_history(kit) or []:
            if isinstance(h, dict) and h.get('sku'):
                lots.setdefault(h['sku'], set()).add(_num(h.get('at', h.get('made_at')), 0))
        hit5, hit15 = set(), set()
        for w in words:
            hits = [c['sku'] for c in catalog if w in str(c.get('name', '')) or w in str(c.get('category', ''))][:15]
            hit5.update(hits[:5]); hit15.update(hits)
        fallback = not sold
        excluded, cands, refill = {}, [], 0
        def ex(r): excluded[r] = excluded.get(r, 0) + 1
        for c in catalog:
            k = c['sku']; lp = _num(c.get('list_price')); sh = _num(c.get('shelf_hours'), 0)
            n = sold.get(k, 0); na = len(askers.get(k, ()))
            if k not in hit15 and n == 0 and na == 0:
                continue
            if k in surge: ex('surge'); continue
            if stockers.get(k, 0) > 2 or k in STATIC_HERD: ex('herd'); continue
            if lp > 15000 and n < 3: ex('pricey_unsold'); continue
            if c.get('kind') == 'goods' and na == 0: ex('goods_unasked'); continue
            if sh < 24: ex('short_shelf'); continue
            last_sale = max([t or 0 for s2, t in ours if s2 == k] or [0])
            if len([a for a in lots.get(k, ()) if a > last_sale]) >= 3: ex('three_windows_no_sale'); continue
            if fallback and not (k in hit5 and lp < 15000): continue
            score = 3 * min(n, 5) + (2 if k in hit5 else 1 if k in hit15 else 0) + 2 * min(na, 2)
            qty = 2 if sh <= 96 else 3
            why = 'sold %d/2h, asked %d, %s' % (n, na, 'top5' if k in hit5 else 'top15' if k in hit15 else '-')
            if held.get(k):
                lot = max(lots.get(k, {None}) - {None} or {None}, default=None) if lots.get(k) else None
                qty = len([1 for s2, t in ours if s2 == k and lot is not None and (t or 0) > lot])
                refill += 1
                why += '; hold %d unsold, refill %d' % (held[k], qty)
            cands.append((score, stockers.get(k, 0), lp, k, c, qty, why))
        cands.sort(key=lambda x: (-x[0], x[1], x[2]))
        items, cost = [], 0.0
        for score, nst, lp, k, c, qty, why in cands[:15]:
            add = 0.6 * lp * qty
            if cost + add > budget:
                break
            cost += add
            items.append({'sku': k, 'name': c.get('name'), 'qty': qty, 'list_price': int(lp), 'score': score, 'why': why})
        plan = {'made_at': now, 'items': items}
        save_plan(plan)
        return {'ok': True, 'made_at': now, 'items': items, 'est_cost': int(cost), 'budget': budget, 'fallback': fallback, 'excluded': excluded, 'held_refill': refill, 'warnings': warnings}
    except Exception as ex:
        return {'ok': False, 'error': '%s: %s' % (type(ex).__name__, ex), 'warnings': warnings}
