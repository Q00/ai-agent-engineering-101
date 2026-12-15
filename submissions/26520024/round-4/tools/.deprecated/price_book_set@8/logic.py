import json, math, httpx, statistics
from email.utils import parsedate_to_datetime

FOOD_WORDS = ['식품','음식','food','채소','야채','나물','과일','정육','고기','수산','생선','유제품','우유','계란','달걀','라면','면','김치','반찬','빵','베이커리','과자','간식','떡','음료','두부','쌀','곡물','신선','냉장','냉동','가공식품']
GRADE_PCT = {'A': 0.77, 'B': 0.64, 'C': 0.51}
FEE = 210
MARGIN = 300
MIN_HOURS = 6.0
MIN_ASKS_DEFAULT = {'G08f8a849': {'C': 15900, 'B': 18500, 'A': 18800}, 'G0467ce40': {'C': 13600, 'B': 16200}}
OVERRIDE_HOLD_S = 6 * 3600

def load_min_asks():
    try:
        d = json.load(open('min_asks.json', encoding='utf-8'))
        if isinstance(d, dict) and d:
            out = {}
            for s, v in d.items():
                if isinstance(v, dict):
                    out[s] = {str(g).upper(): int(x) for g, x in v.items() if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0}
            if out:
                return out
    except Exception:
        pass
    return {k: dict(v) for k, v in MIN_ASKS_DEFAULT.items()}

def min_for(mins, sku, grade):
    v = (mins or {}).get(sku)
    if isinstance(v, dict):
        x = v.get(grade)
        if isinstance(x, (int, float)) and x > 0:
            return int(x)
    return None

def load_overrides():
    # {unit_id: {ts, grade, ask}} from overrides.json and the override marks in prices.json
    out = {}
    def add(uid, r, gdef=None):
        if not uid or not isinstance(r, dict):
            return
        ts = _ts(r.get('override_ts') or r.get('ts') or r.get('at') or r.get('set_at') or r.get('overridden_at'))
        if ts is None:
            return
        g = r.get('override_grade') or r.get('grade') or gdef
        rec = {'ts': ts, 'grade': str(g).upper() if g else None, 'ask': r.get('ask')}
        old = out.get(str(uid))
        if old is None or ts > old['ts']:
            out[str(uid)] = rec
    try:
        d = json.load(open('overrides.json', encoding='utf-8'))
    except Exception:
        d = None
    if isinstance(d, list):
        for r in d:
            if isinstance(r, dict):
                add(r.get('unit'), r)
    elif isinstance(d, dict):
        for k, v in d.items():
            if not isinstance(v, dict):
                continue
            if any(x in v for x in ('ts', 'override_ts', 'at', 'set_at', 'overridden_at')):
                add(k, v)
            else:
                for u2, r in v.items():
                    add(u2, r)
    try:
        p = json.load(open('prices.json', encoding='utf-8'))
        for us in (p.get('by_sku') or {}).values():
            if isinstance(us, dict):
                for uid, r in us.items():
                    if isinstance(r, dict) and (r.get('override_ts') or r.get('overridden_at')):
                        add(uid, r)
    except Exception:
        pass
    return out

def _get(kit, path, token=None):
    h = {'authorization': 'Bearer ' + token} if token else {}
    return httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=15)

def load_inventory(kit):
    try:
        r = _get(kit, '/api/inventory', kit.token('shop'))
        if r.status_code != 200:
            return {'_error': 'inventory HTTP %s: %s' % (r.status_code, r.text[:200])}
        return r.json()
    except Exception as e:
        return {'_error': 'inventory %s: %s' % (type(e).__name__, e)}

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

def load_ledger(kit):
    # None means 'unknown' (fetch failed), never 'nothing sold'
    try:
        r = _get(kit, '/api/ledger?after=-3000')
        if r.status_code != 200:
            return None
        b = r.json()
        e = b if isinstance(b, list) else (b.get('entries') or b.get('ledger') or b.get('items') if isinstance(b, dict) else None)
        return e if isinstance(e, list) else None
    except Exception:
        return None

def ledger_recent_settles(entries, now):
    n = 0
    for e in entries or []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else e
        ts = _ts(e.get('ts') or d.get('ts'))
        if ts is not None and now is not None and ts < now - 86400:
            continue
        n += 1
    return n

def _grade_of(d):
    if not isinstance(d, dict):
        return None
    g = d.get('grade') or d.get('claim')
    if isinstance(g, dict):
        g = g.get('grade')
    if not g:
        c = d.get('cert')
        if isinstance(c, dict):
            g = c.get('grade')
    return str(g).upper() if g else None

def ledger_medians(entries, now):
    acc = {}
    for e in entries or []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else e
        ts = _ts(e.get('ts') or d.get('ts'))
        if ts is not None and now is not None and ts < now - 86400:
            continue
        sku = d.get('sku') or d.get('item')
        g = _grade_of(d) or _grade_of(e)
        amt = d.get('amount') if d.get('amount') is not None else e.get('amount')
        if not sku or not g or not isinstance(amt, (int, float)) or amt <= 0:
            continue
        acc.setdefault((sku, g), []).append(amt)
    return {k: int(round(statistics.median(v))) for k, v in acc.items()}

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

def unit_floor(ask):
    return math.floor(ask * 0.01) + FEE + MARGIN

def c_rung(hl):
    if hl is None or hl >= 168:
        return 0.62, '168+'
    if hl >= 48:
        return 0.54, '48-168'
    if hl >= 6:
        return 0.45, '6-48'
    return 0.34, '<6'

def market_ask(sku, grade, lp, food, asks_in, med=None, hl=None):
    a = asks_in.get(sku)
    if isinstance(a, dict):
        v = a.get(grade)
        if isinstance(v, (int, float)) and v > 0:
            return int(round(v)), 'asks'
    elif isinstance(a, (int, float)) and a > 0:
        return int(round(a)), 'asks'
    m = (med or {}).get((sku, grade))
    if food and grade == 'C':
        rp = int(round(lp * c_rung(hl)[0])) if isinstance(lp, (int, float)) and lp > 0 else None
        mv = int(m) if isinstance(m, (int, float)) and m > 0 else None
        if rp is not None and mv is not None:
            return (mv, 'ledger') if mv < rp else (rp, 'rung')
        if rp is not None:
            return rp, 'rung'
        if mv is not None:
            return mv, 'ledger'
        return None, None
    if isinstance(m, (int, float)) and m > 0:
        return int(m), 'ledger'
    if isinstance(lp, (int, float)) and lp > 0:
        if not food:
            return int(round(lp * GRADE_PCT['C'] * 0.75)), 'goods75C'
        return int(round(lp * GRADE_PCT.get(grade, 0.51))), 'list'
    return None, None

def _ts(v):
    try:
        return float(v)
    except Exception:
        return None

def ledger_sold_skus(entries, now):
    out = set()
    for e in entries or []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else e
        ts = _ts(e.get('ts') or d.get('ts'))
        if ts is not None and now is not None and ts < now - 86400:
            continue
        s = d.get('sku') or d.get('item')
        if s:
            out.add(s)
    return out

def slow_markdown(ask, ish, lp):
    days = max(0, int((ish - 48) // 24)) if ish is not None else 0
    a = int(round(ask * 0.85 * (0.95 ** days)))
    if isinstance(lp, (int, float)) and lp > 0:
        a = max(a, int(math.ceil(lp * 0.30)))
    return a

def goods_markdown(ask, ish):
    days = max(0, int((ish - 48) // 24))
    a = int(round(ask * (0.5 ** days)))
    for _ in range(3):
        a = max(a, unit_floor(a) + 300)
    return a

def run(args, kit):
    try:
        args = args or {}
        asks_in = args.get('asks') or {}
        if not isinstance(asks_in, dict):
            asks_in = {}
        inv = load_inventory(kit)
        if not isinstance(inv, dict) or inv.get('_error'):
            return {'ok': False, 'error': (inv or {}).get('_error', 'bad inventory') if isinstance(inv, dict) else 'bad inventory'}
        now = load_now(kit) or _ts(inv.get('now'))
        if now is None:
            return {'ok': False, 'error': 'no market time'}
        units = inv.get('units') or inv.get('stock') or []
        if not isinstance(units, list) or not units:
            return {'ok': False, 'error': 'inventory has no units'}
        catalog = load_catalog(kit)
        try:
            mins = load_min_asks() or {}
        except Exception:
            mins = {k: dict(v) for k, v in MIN_ASKS_DEFAULT.items()}
        try:
            ovs = load_overrides() or {}
        except Exception:
            ovs = {}
        n_min, n_ov = 0, 0
        try:
            led = load_ledger(kit)
            ledger_ok = isinstance(led, list) and ledger_recent_settles(led, now) > 0
            med = ledger_medians(led or [], now)
            sold = ledger_sold_skus(led or [], now)
        except Exception:
            med, sold, ledger_ok = {}, set(), False
        marked = {'slow': 0, 'goods_clear': 0}
        by_sku, no_price, excluded, rows = {}, [], 0, []
        rungs = {'168+': 0, '48-168': 0, '6-48': 0, '<6': 0}
        for u in units:
            if not isinstance(u, dict):
                continue
            sku, uid = u.get('sku'), u.get('unit') or u.get('id') or u.get('unit_id')
            if not sku or not uid:
                continue
            grade = str(u.get('grade') or 'C').upper()
            exp = _ts(u.get('expires_at') or u.get('expires'))
            hl = None
            if exp is not None:
                hl = (exp - now) / 3600.0
                if hl <= 0:
                    excluded += 1
                    continue
            c = catalog.get(sku, {})
            food = is_food(u, c)
            lp = u.get('list_price') or c.get('list_price')
            ask, src = market_ask(sku, grade, lp, food, asks_in, med, hl)
            if ask is not None and food and hl is not None and hl < 6 and src != 'asks' and isinstance(lp, (int, float)) and lp > 0:
                cap6 = int(round(lp * 0.34))
                if cap6 < ask:
                    ask, src = cap6, 'under6'
            if ask is None or ask <= 0:
                no_price.append(sku)
                continue
            if food and grade == 'C' and src != 'asks':
                rungs[c_rung(hl)[1]] += 1
            got = _ts(u.get('acquired_at') or u.get('bought_at') or u.get('received_at') or u.get('supplied_at') or u.get('created_at'))
            ish = None if got is None else round((now - got) / 3600.0, 1)
            if src != 'asks':
                if ledger_ok and food and sku not in sold:
                    ask = slow_markdown(ask, ish, lp)
                    src = src + '+slow'
                    marked['slow'] += 1
                elif ledger_ok and not food and ish is not None and ish >= 48:
                    ask = goods_markdown(ask, ish)
                    src = src + '+goods_clear'
                    marked['goods_clear'] += 1
                elif ish is not None and ish > 24:
                    ask = int(round(ask * 0.97))
            mn = min_for(mins, sku, grade)
            ov = ovs.get(str(uid))
            okept = False
            if ov and ov['ts'] <= now + 300 and now - ov['ts'] <= OVERRIDE_HOLD_S and (ov['grade'] is None or ov['grade'] == grade) and isinstance(ov.get('ask'), (int, float)) and not isinstance(ov.get('ask'), bool) and ov['ask'] > 0:
                ask, src, okept = int(round(ov['ask'])), 'override', True
                n_ov += 1
            if mn and ask < mn:
                ask = mn
                src = src + '+min'
                n_min += 1
            fl = unit_floor(ask)
            if ask < fl:
                ask = fl
                fl = unit_floor(ask)
                ask = max(ask, fl)
            if grade == 'C' or (food and hl is not None and hl < 48):
                hm = max(fl, int(round(ask * 0.85)))
            else:
                hm = ask
            if mn and grade == 'C':
                hm = max(hm, min(ask, int(math.ceil(mn * 0.95))))
            name = str(u.get('name') or c.get('name') or sku)
            cost = u.get('cost')
            by_sku.setdefault(sku, {})[uid] = {'ask': int(ask), 'floor': int(fl), 'haggle_min': int(hm), 'grade': grade, 'hours_left': None if hl is None else round(hl, 1), 'name': name, 'food': food, 'in_stock_h': ish, 'source': src, 'cost': cost if isinstance(cost, (int, float)) else None}
            if okept:
                by_sku[sku][uid]['override_ts'] = ov['ts']
                by_sku[sku][uid]['override_grade'] = grade
            rows.append((hl if hl is not None else 1e9, '%s %s %s a%d f%d h%d' % (sku, str(uid)[-6:], grade, ask, fl, hm)))
        floors, asks, out = {}, {}, {}
        for sku, us in by_sku.items():
            fmax = max(v['floor'] for v in us.values())
            amin = min(v['ask'] for v in us.values())
            floors[sku] = fmax
            asks[sku] = max(amin, fmax)
            g = sorted(set(v['grade'] for v in us.values()))
            out[sku] = {'ask': asks[sku], 'floor': fmax, 'grade': ''.join(g), 'units': len(us)}
        out.update({'by_sku': by_sku, 'asks': asks, 'floors': floors, 'now': now, 'version': 5})
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
        rows.sort()
        return {'ok': True, 'ledger_unavailable': not ledger_ok, 'written': len(by_sku), 'units': sum(len(v) for v in by_sku.values()), 'excluded_expired': excluded, 'c_food_rungs': rungs, 'skus_no_price': sorted(set(no_price))[:20], 'marked': marked, 'min_applied': n_min, 'overrides_kept': n_ov, 'note': 'floor=floor(ask*1%)+510; sign with by_sku[sku][unit]', 'rows': [r[1] for r in rows[:15]]}
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
