import json, math, httpx
from email.utils import parsedate_to_datetime

FOOD_WORDS = ['식품','음식','food','채소','야채','나물','과일','정육','고기','수산','생선','유제품','우유','계란','달걀','라면','면','김치','반찬','빵','베이커리','과자','간식','떡','음료','두부','쌀','곡물','신선','냉장','냉동','가공식품']
GRADE_PCT = {'A': 0.75, 'B': 0.60, 'C': 0.45}
FEE = 210

def _get(kit, path, token=None):
    h = {'authorization': 'Bearer ' + token} if token else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=15)
    return r

def load_inventory(kit):
    r = _get(kit, '/api/inventory', kit.token('shop'))
    if r.status_code != 200:
        return {'_error': 'inventory HTTP %s: %s' % (r.status_code, r.text[:200])}
    return r.json()

def load_now(kit):
    try:
        r = _get(kit, '/api/restock')
        if r.status_code == 200:
            n = (r.json() or {}).get('now')
            if n:
                return float(n)
        d = r.headers.get('date')
        if d:
            return parsedate_to_datetime(d).timestamp()
    except Exception:
        pass
    return None

def load_catalog(kit):
    try:
        r = _get(kit, '/api/catalog')
        if r.status_code != 200:
            return {}
        b = r.json()
        items = b if isinstance(b, list) else (b.get('items') or b.get('catalog') or b.get('skus') or [])
        out = {}
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict):
                s = it.get('sku') or it.get('id')
                if s:
                    out[s] = it
        return out
    except Exception:
        return {}

def is_food(u, c):
    for src in (u, c or {}):
        f = src.get('food')
        if isinstance(f, bool):
            return f
        k = str(src.get('kind') or src.get('type') or '').lower()
        if k in ('food', 'fresh', 'grocery'):
            return True
        if k in ('goods', 'nonfood', 'non-food'):
            return False
    cat = ' '.join(str(x) for x in [u.get('category'), u.get('category_path'), (c or {}).get('category'), (c or {}).get('category_path')] if x).lower()
    return any(w in cat for w in FOOD_WORDS)

def unit_floor(cost, ask, margin):
    return cost + math.floor(ask * 0.01) + FEE + math.ceil(margin * cost)

def price_unit(cost, base_ask, margin):
    # solve ask/floor jointly; floor uses P = the final ask
    if base_ask is None:
        ask = math.ceil((cost + FEE + math.ceil(margin * cost)) / 0.99 * 1.10)
        for _ in range(8):
            fl = unit_floor(cost, ask, margin)
            na = math.ceil(fl * 1.10)
            if na == ask:
                break
            ask = na
    else:
        ask = int(base_ask)
    for _ in range(8):
        fl = unit_floor(cost, ask, margin)
        na = max(ask, math.ceil(fl * 1.03))
        if na == ask:
            break
        ask = na
    return ask, unit_floor(cost, ask, margin)

def clearance_price(cost):
    return math.ceil((cost + FEE) / 0.99)

def run(args, kit):
    try:
        args = args or {}
        asks_in = args.get('asks') or {}
        ch = float(args.get('clearance_hours') or 6)
        margin = max(15.0, float(args.get('margin_pct') or 15)) / 100.0
        inv = load_inventory(kit)
        if not isinstance(inv, dict) or inv.get('_error'):
            return {'ok': False, 'error': (inv or {}).get('_error', 'bad inventory')}
        now = load_now(kit) or (float(inv['now']) if inv.get('now') else None)
        if now is None:
            return {'ok': False, 'error': 'no market time'}
        units = inv.get('units') or inv.get('stock') or []
        if not isinstance(units, list) or not units:
            return {'ok': False, 'error': 'inventory has no units'}
        catalog = load_catalog(kit)
        by_sku, null_floor, excluded, rows = {}, [], 0, []
        for u in units:
            if not isinstance(u, dict):
                continue
            sku, uid = u.get('sku'), u.get('unit') or u.get('id') or u.get('unit_id')
            if not sku or not uid:
                continue
            grade = str(u.get('grade') or 'C').upper()
            exp = u.get('expires_at') or u.get('expires')
            hl = None
            if exp:
                hl = (float(exp) - now) / 3600.0
                if hl < 1.0:
                    excluded += 1
                    continue
            c = catalog.get(sku, {})
            food = is_food(u, c)
            cost, est = u.get('cost'), False
            if not isinstance(cost, (int, float)) or cost <= 0:
                lp = u.get('list_price') or c.get('list_price')
                if isinstance(lp, (int, float)) and lp > 0:
                    cost, est = math.ceil(lp * GRADE_PCT.get(grade, 0.45)), True
                else:
                    null_floor.append(sku)
                    continue
            cost = int(math.ceil(cost))
            shelf = u.get('shelf_life_hours') or c.get('shelf_life_hours')
            clr = False
            if food and hl is not None:
                if hl < ch or (isinstance(shelf, (int, float)) and shelf > 0 and hl < shelf / 4.0):
                    clr = True
            if clr:
                ask = fl = clearance_price(cost)
            else:
                ask, fl = price_unit(cost, asks_in.get(sku), margin)
            if fl is None:
                null_floor.append(sku)
                continue
            by_sku.setdefault(sku, {})[uid] = {'ask': int(ask), 'floor': int(fl), 'cost': cost, 'cost_estimated': est, 'grade': grade, 'hours_left': None if hl is None else round(hl, 1), 'clearance': clr, 'food': food}
            rows.append((hl if hl is not None else 1e9, '%s %s %s c%d f%d a%d%s' % (sku, uid[-6:], grade, cost, fl, ask, ' CLR' if clr else '')))
        floors, asks, out = {}, {}, {}
        for sku, us in by_sku.items():
            fmax = max(v['floor'] for v in us.values())
            amin = min(v['ask'] for v in us.values())
            floors[sku] = fmax
            asks[sku] = max(amin, fmax)
            g = sorted(set(v['grade'] for v in us.values()))
            out[sku] = {'ask': asks[sku], 'floor': fmax, 'grade': ''.join(g), 'units': len(us)}
        out.update({'by_sku': by_sku, 'asks': asks, 'floors': floors, 'now': now})
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
        rows.sort()
        return {'ok': True, 'written': len(by_sku), 'units': sum(len(v) for v in by_sku.values()), 'excluded_under_1h': excluded, 'skus_with_null_floor': sorted(set(null_floor)), 'note': 'floors[sku]=max unit floor; sign with by_sku[sku][unit]', 'rows': [r[1] for r in rows[:20]]}
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
