import json, math, os, httpx, statistics
from email.utils import parsedate_to_datetime

FOOD_WORDS = ['식품','음식','food','채소','야채','나물','과일','정육','고기','수산','생선','유제품','우유','계란','달걀','라면','면','김치','반찬','빵','베이커리','과자','간식','떡','음료','두부','쌀','곡물','신선','냉장','냉동','가공식품']
GRADE_PCT = {'A': 0.77, 'B': 0.63, 'C': 0.51}
GRADE_SCALE = {'A': 1.0, 'B': 0.82, 'C': 0.6}
LIST_RATIO = {'A': 0.77, 'B': 0.64, 'C': 0.52}
PREV_OVERRIDE_HOLD_S = 2 * 3600
FEE = 210
MARGIN = 300
MIN_HOURS = 6.0
# Owner decision (v10): per-SKU minimum asks (min_asks.json, rice G08f8a849 / G0467ce40) are dropped on purpose.
# They priced rice above what the market pays (B 18,500 vs paid 15,900; A 18,800 vs 16,730) and it did not sell.
# The market's paid price now sets the ask; every ask still keeps floor(ask*1%)+510.
OVERRIDE_HOLD_S = 6 * 3600
# v27: no built-in owner values. run() fills OWNER_ASKS / RICE_FLOOR / OWNER_HM from owner_asks.json
# (else gateway_state.json owner_asks) on every run; if neither gives any row, run() writes nothing.
OWNER_ASKS = {}
OWNER_HM = {}
RICE_FLOOR = OWNER_ASKS

AF_FILES = ('ask_floor.json', 'gateway_state/gateway/state.json', 'gateway_state.json', 'gateway.json', 'state.json')
# v18: no ask_floor source at all is NOT ok (asks are then never lowered under the previous prices.json asks),
# unless the owner marks it deliberately absent with the file ask_floor.none.
AF_ABSENT_MARKER = 'ask_floor.none'
OV_FILE = 'prices_override.json'

def _int(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return int(round(x)) if x > 0 else None
    if isinstance(x, str):
        try:
            v = float(x.strip().replace(',', ''))
        except Exception:
            return None
        return int(round(v)) if v > 0 else None
    return None

def _read_tol(path):
    # (data, error): a missing or empty file is ({}, None); a malformed one is (None, reason)
    if not os.path.exists(path):
        return {}, None
    try:
        with open(path, encoding='utf-8') as f:
            txt = f.read()
    except Exception as e:
        return None, 'unreadable: %s' % type(e).__name__
    if not txt.strip():
        return {}, None
    try:
        return json.loads(txt), None
    except Exception as e:
        return None, 'bad json: %s' % str(e)[:60]

def norm_grade_rows(d, errs, fname):
    # accepts {sku:{G:ask}}, {sku:{G:{ask,haggle_min}}}, {'sku:G': ask|{ask}}, [{sku,grade,ask}] (or {rows|overrides:[...]})
    # -> ({'sku:G': {ask, haggle_min?, set_at?}} plus unit-id rows passed through, bad_skus); None when not an object
    out, bad = {}, set()
    def put(sku, G, v):
        G = str(G).upper()
        if G not in ('A', 'B', 'C'):
            return
        if isinstance(v, dict):
            a, h, t = _int(v.get('ask')), _int(v.get('haggle_min')), v.get('set_at')
        else:
            a, h, t = _int(v), None, None
        if a is None:
            errs.append([fname, '%s:%s bad ask' % (sku, G)])
            bad.add(str(sku))
            return
        r = {'ask': a}
        if h:
            r['haggle_min'] = h
        if _num(t):
            r['set_at'] = t
        out['%s:%s' % (sku, G)] = r
    if isinstance(d, dict) and isinstance(d.get('rows') or d.get('overrides'), list):
        d = d.get('rows') or d.get('overrides')
    if isinstance(d, list):
        for r in d:
            if isinstance(r, dict) and r.get('sku') and r.get('grade'):
                put(r['sku'], r['grade'], r)
            else:
                errs.append([fname, 'bad row'])
        return out, bad
    if not isinstance(d, dict):
        errs.append([fname, 'not an object'])
        return None, bad
    for k, v in d.items():
        k = str(k)
        if ':' in k:
            s, G = k.rsplit(':', 1)
            put(s, G, v)
        elif isinstance(v, dict) and 'ask' in v:
            a = _int(v.get('ask'))
            if a is None:
                errs.append([fname, '%s bad ask' % k])
                bad.add(k)
            else:
                vv = dict(v)
                vv['ask'] = a
                out[k] = vv
        elif isinstance(v, dict):
            for G, x in v.items():
                put(k, G, x)
        else:
            a = _int(v)
            if a is None:
                errs.append([fname, '%s bad value' % k])
                bad.add(k)
            else:
                out[k] = a
    return out, bad

def _af_raw(errs):
    for p in AF_FILES:
        d, e = _read_tol(p)
        if e:
            errs.append([p, e])
            return None, p
        if isinstance(d, dict) and isinstance(d.get('ask_floor'), (dict, list)):
            return d['ask_floor'], p
        if p == 'ask_floor.json' and d:
            return d, p
    return {}, None

def check_floor_files():
    # missing files count as ok (empty); fatal = a file that does not parse at all
    errs, fatal, bad = [], False, set()
    d, e = _read_tol(OV_FILE)
    if e:
        errs.append([OV_FILE, e])
        fatal = True
    elif d:
        o, b = norm_grade_rows(d, errs, OV_FILE)
        bad |= b
        if o is None:
            fatal = True
    a, p = _af_raw(errs)
    if a is None:
        pass  # an unreadable ask_floor uses the fallback (owner-file asks + ask_floor.last_good.json, never under previous asks); an unreadable owner_asks file refuses to write (see run)
    elif a:
        o, b = norm_grade_rows(a, errs, p)
        bad |= b
        if o is None:
            fatal = True
    return {'errors': errs, 'fatal': fatal, 'bad_skus': sorted(bad)}

def load_floor_files_ok():
    if check_floor_files()['errors']:
        return False
    return _af_raw([])[1] is not None or os.path.exists(AF_ABSENT_MARKER)

def ask_floor_source():
    try:
        return _af_raw([])[1]
    except Exception:
        return None

STARCH_C_MIN = 560
STARCH_WORDS = ('전분',)

def floor_gate():
    # v22: the owner's ask_floor must be present, parse and be non-empty before anything is written
    try:
        errs = []
        a, p = _af_raw(errs)
        if a is None or errs:
            return False, 'unparseable'
        if p is None:
            return False, 'missing'
        if not a:
            return False, 'empty'
        o, _ = norm_grade_rows(a, [], p)
        if not o:
            return False, 'empty'
        return True, p
    except Exception as e:
        return False, 'error %s' % type(e).__name__

def apply_starch_min(by_sku):
    n = 0
    for sku, us in by_sku.items():
        if not isinstance(us, dict):
            continue
        for k, v in us.items():
            if not isinstance(v, dict) or not _num(v.get('ask')):
                continue
            if str(v.get('grade') or '').upper() != 'C' or not any(w in str(v.get('name') or '') for w in STARCH_WORDS):
                continue
            if v['ask'] < STARCH_C_MIN:
                a = STARCH_C_MIN
                f = unit_floor(a)
                h = v.get('haggle_min') if _num(v.get('haggle_min')) else a
                v.update({'ask': a, 'floor': f, 'haggle_min': int(max(f, min(int(h), a)))})
                n += 1
    return n

def apply_book_floors(by_sku, af_map, ov_sg, ov_raw, prev_by, files_ok, catalog, u_by, now):
    # final ask = max(computed, ask_floor, sku:grade override); without floor files never under the old ask.
    # Writes A, B and C rows for every held SKU (source 'book'). Returns [[sku, grade, computed, final]].
    kept, seen = [], set()
    def fl_for(sku, G):
        # v16: minimum = max(ask_floor or RICE_FLOOR, prices_override row). An override may raise the ask and wins
        # over the ladder, old asks and old rows, but never goes under the owner's ask_floor.
        # v19: the owner's rice floors always hold, also when ask_floor has a rice row missing a grade.
        afs = af_map.get(sku) if isinstance(af_map.get(sku), dict) else {}
        c = []
        for v in (afs.get(G), RICE_FLOOR.get(sku, {}).get(G)):
            if _num(v):
                c.append(int(round(v)))
        o = ov_sg.get((sku, G))
        if _num(o):
            c.append(int(round(o)))
        return max(c) if c else None
    def hm_of(sku, G, ask, food, hl):
        f = unit_floor(ask)
        r = ov_raw.get('%s:%s' % (sku, G)) if isinstance(ov_raw, dict) else None
        if isinstance(r, dict) and _num(r.get('haggle_min')):
            h = int(round(r['haggle_min']))
        elif sku in OWNER_HM and (G == 'C' or (food and hl is not None and hl < 48)):
            h = max(OWNER_HM[sku], int(round(ask * 0.85)))
        elif G == 'C' or (food and hl is not None and hl < 48):
            h = int(round(ask * 0.85))
        else:
            h = ask
        return max(f, min(h, ask))
    def lift(a):
        a = max(int(a), unit_floor(a))
        return max(a, unit_floor(a))
    def note(sku, G, comp, fin):
        if (sku, G) not in seen:
            seen.add((sku, G))
            kept.append([sku, G, int(comp), int(fin)])
    for sku, us in by_sku.items():
        units = {k: v for k, v in us.items() if k not in ('A', 'B', 'C') and isinstance(v, dict)}
        if not units:
            continue
        pus = prev_by.get(sku) if isinstance(prev_by.get(sku), dict) else {}
        for uid, v in units.items():
            hl, G = v.get('hours_left'), str(v.get('grade') or 'C').upper()
            if v.get('food') and hl is not None and hl < 6:
                continue
            comp = fin = int(v['ask'])
            f0 = fl_for(sku, G)
            if f0:
                fin = max(fin, f0)
            if not files_ok and not _num(ov_sg.get((sku, G))):
                pv = pus.get(uid)
                if isinstance(pv, dict) and _num(pv.get('ask')) and str(pv.get('grade') or G).upper() == G:
                    fin = max(fin, int(round(pv['ask'])))
            if fin > comp:
                fin = lift(fin)
                v.update({'ask': fin, 'floor': unit_floor(fin), 'haggle_min': int(hm_of(sku, G, fin, v.get('food'), hl)), 'source': 'ask_floor'})
                note(sku, G, comp, fin)
        u0 = u_by.get(str(next(iter(units)))) or {}
        lp = u0.get('list_price') or (catalog.get(sku) or {}).get('list_price')
        food = bool(next(iter(units.values())).get('food'))
        name = next(iter(units.values())).get('name') or sku
        for G in ('A', 'B', 'C'):
            row = us.get(G)
            f0 = fl_for(sku, G)
            if isinstance(row, dict) and _num(row.get('ask')) and row.get('source') != 'book':
                if f0 and row['ask'] < f0:
                    comp = int(round(row['ask']))
                    row = dict(row)
                    a = lift(f0)
                    row.update({'ask': a, 'floor': unit_floor(a), 'haggle_min': int(hm_of(sku, G, a, food, None))})
                    us[G] = row
                    note(sku, G, comp, a)
                continue
            gu = [v['ask'] for v in units.values() if str(v.get('grade')).upper() == G]
            comp = min(gu) if gu else ladder_base(G, lp, food, None)[0]
            c = [x for x in (comp, f0) if _num(x)]
            if not files_ok and isinstance(row, dict) and _num(row.get('ask')):
                c.append(int(round(row['ask'])))
            if not c:
                continue
            a = lift(max(c))
            if comp is not None and a > comp and f0 and a == lift(f0):
                note(sku, G, comp, a)
            us[G] = {'ask': a, 'floor': unit_floor(a), 'haggle_min': int(hm_of(sku, G, a, food, None)), 'grade': G,
                     'hours_left': None, 'name': str(name), 'food': food, 'source': 'book', 'set_at': now}
    return kept

def _read_json(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return None

def merge_overrides(a, b):
    # a: prices_override.json dict; b: overrides.json written by prices_override (dict, or list of {sku, grade, ask} / {unit, ask})
    # overrides.json is never cleared, so a row there without set_at would be stamped 'now' on every run and
    # outlive its 6 h hold forever. Such rows are ignored; a key already in prices_override.json keeps its own set_at.
    out = dict(a) if isinstance(a, dict) else {}
    if isinstance(b, dict):
        rows = b.get('overrides') if isinstance(b.get('overrides'), list) else None
        if rows is None:
            for k, v in b.items():
                if isinstance(v, dict) and _num(v.get('set_at')):
                    out.setdefault(str(k), v)
            return out
        b = rows
    for r in b if isinstance(b, list) else []:
        if not isinstance(r, dict) or not _num(r.get('ask')) or not _num(r.get('set_at')):
            continue
        v = {'ask': int(round(r['ask'])), 'set_at': r['set_at']}
        if r.get('unit'):
            if r.get('grade'):
                v['grade'] = str(r['grade']).upper()
            out.setdefault(str(r['unit']), v)
        elif r.get('sku') and r.get('grade'):
            out.setdefault('%s:%s' % (r['sku'], str(r['grade']).upper()), v)
    return out

def load_ask_floor():
    # ask_floor.json or gateway state {ask_floor: ...}, any accepted shape -> {sku: {grade: int}}
    a, p = _af_raw([])
    if not a:
        return {}
    o, _ = norm_grade_rows(a, [], p)
    out = {}
    for k, v in (o or {}).items():
        if ':' in k and isinstance(v, dict):
            s, G = k.rsplit(':', 1)
            out.setdefault(s, {})[G] = v['ask']
    return out

LEGACY_OVERRIDE_FILES = ('overrides.json',)

def remove_legacy_overrides():
    # v15: prices_override.json is the single override source; legacy files (e.g. overrides.json holding
    # G08f8a849:C=12958) are deleted. Returns (removed, still_present).
    removed, left = [], []
    for p in LEGACY_OVERRIDE_FILES:
        if os.path.exists(p):
            try:
                os.remove(p)
                removed.append(p)
            except Exception:
                left.append(p)
    return removed, left

def load_overrides():
    # only prices_override.json, any accepted shape, normalised to 'sku:G' rows; missing or malformed -> {}
    d, e = _read_tol(OV_FILE)
    if e or not d:
        return {}
    o, _ = norm_grade_rows(d, [], OV_FILE)
    return o or {}

def save_overrides(d):
    with open('prices_override.json.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace('prices_override.json.tmp', 'prices_override.json')

def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0

def parse_overrides(d, inv_ids, grades=None, now=None):
    # returns units, sg, drop, new_raw (stamped with grade/set_at), stale count
    grades = grades or {}
    units, sg, drop, new, stale = {}, {}, [], {}, 0
    def fresh(t):
        return now is None or not _num(t) or now - float(t) <= OVERRIDE_HOLD_S
    for k, v in (d or {}).items():
        k = str(k)
        if k in inv_ids:
            x = v.get('ask') if isinstance(v, dict) else v
            if not _num(x):
                drop.append(k)
                continue
            g0 = str((v.get('grade') if isinstance(v, dict) else None) or grades.get(k) or '').upper()
            t0 = v.get('set_at') if isinstance(v, dict) else None
            if not _num(t0):
                t0 = now
            if g0 != grades.get(k, g0) or not fresh(t0):
                stale += 1
                drop.append(k)
                continue
            units[k] = int(round(x))
            new[k] = {'ask': units[k], 'grade': g0, 'set_at': t0}
        elif ':' in k and (_num(v) or (isinstance(v, dict) and _num(v.get('ask')))):
            s, gg = k.rsplit(':', 1)
            x = v['ask'] if isinstance(v, dict) else v
            t0 = v.get('set_at') if isinstance(v, dict) else None
            if not _num(t0):
                t0 = now
            if not fresh(t0):
                stale += 1
                drop.append(k)
                continue
            sg[(s, gg.upper())] = int(round(x))
            new[k] = {'ask': int(round(x)), 'set_at': t0}
            if isinstance(v, dict) and _num(v.get('haggle_min')):
                new[k]['haggle_min'] = int(round(v['haggle_min']))
        elif isinstance(v, dict) and ('ask' in v or 'grade' in v):
            if v.get('grade') and _num(v.get('ask')):
                G = str(v['grade']).upper()
                t0 = v.get('set_at') if _num(v.get('set_at')) else now
                if not fresh(t0):
                    stale += 1
                    drop.append(k)
                    continue
                sg[(k, G)] = int(round(v['ask']))
                new[k] = {'grade': G, 'ask': sg[(k, G)], 'set_at': t0}
            else:
                drop.append(k)
        elif isinstance(v, dict):
            for gg, x in v.items():
                G = str(gg).upper()
                if G in ('A', 'B', 'C') and _num(x):
                    sg[(k, G)] = int(round(x))
                    new['%s:%s' % (k, G)] = {'ask': sg[(k, G)], 'set_at': now}
        else:
            drop.append(k)
    return units, sg, drop, new, stale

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

def ladder_base(grade, lp, food, hl):
    if not isinstance(lp, (int, float)) or lp <= 0:
        return None, None
    if not food:
        return int(round(lp * GRADE_PCT['C'] * 0.75)), 'goods75C'
    if grade == 'C':
        return int(round(lp * c_rung(hl)[0])), 'rung'
    return int(round(lp * GRADE_PCT.get(grade, 0.51))), 'list'

def market_ask(sku, grade, lp, food, asks_in, paid=None, hl=None):
    # paid set: the market's paid price is the ask (C food never above its shelf-life rung); else the ladder. Cap 0.80 x list.
    a = asks_in.get(sku)
    if isinstance(a, dict):
        v = a.get(grade)
        if isinstance(v, (int, float)) and v > 0:
            return int(round(v)), 'asks'
    elif isinstance(a, (int, float)) and a > 0:
        return int(round(a)), 'asks'
    base, bsrc = ladder_base(grade, lp, food, hl)
    if isinstance(paid, (int, float)) and paid > 0:
        # paid is the cap: ask = min(ladder ask, cap)
        if base is not None and base <= paid:
            ask, src = base, bsrc
        else:
            ask, src = int(paid), 'ledger'
    else:
        ask, src = base, bsrc
    if ask is not None and isinstance(lp, (int, float)) and lp > 0:
        cap = int(lp * 0.80)
        if ask > cap:
            ask, src = cap, src + '+cap80'
    return ask, src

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
        try:
            ff = check_floor_files()
        except Exception as e:
            ff = {'errors': [['?', type(e).__name__]], 'fatal': True, 'bad_skus': []}
        if ff['fatal']:
            return {'ok': False, 'error': 'floor_files_unreadable', 'wrote': False, 'detail': 'floor or override file does not parse; nothing written', 'floor_files_ok': False, 'parse_errors': ff['errors'][:6], 'overrides_applied': 0, 'kept_by_floor': [], 'capped_by_market': [], 'written': 0}
        gate_ok, gate_why = floor_gate()
        if gate_ok:
            _FI['source'] = 'ask_floor'
        else:
            _FI['source'] = 'builtin'
            _FI['warning'] = 'ask_floor %s: owner_asks file asks + last good ask_floor used as floors; asks kept >= previous prices.json; other SKUs floor(P*1%%)+510' % gate_why
        catalog = load_catalog(kit)
        inv_ids = set(str(u.get('unit') or u.get('id') or u.get('unit_id')) for u in units if isinstance(u, dict))
        inv_grades = {str(u.get('unit') or u.get('id') or u.get('unit_id')): str(u.get('grade') or 'C').upper() for u in units if isinstance(u, dict)}
        try:
            legacy_removed, legacy_left = remove_legacy_overrides()
        except Exception:
            legacy_removed, legacy_left = [], ['?']
        try:
            ov_raw = load_overrides() or {}
            ov_units, ov_sg, ov_drop, ov_new, ov_stale = parse_overrides(ov_raw, inv_ids, inv_grades, now)
        except Exception:
            ov_raw, ov_units, ov_sg, ov_drop, ov_new, ov_stale = {}, {}, {}, [], {}, 0
        try:
            prev = load_prices()
        except Exception:
            prev = None
        if not isinstance(prev, dict):
            return {'ok': False, 'error': 'prices.json missing or unreadable; nothing written', 'written': 0, 'kept_override': [], 'floored': []}
        prev_by = prev.get('by_sku') if isinstance(prev.get('by_sku'), dict) else {}
        prev_now = _ts(prev.get('now'))
        try:
            if _FI.get('source') == 'builtin':
                # v23.1: fallback also applies the last successfully parsed ask_floor
                af_map = load_last_good_floor() or {}
                if isinstance(af_map, dict) and af_map:
                    _FI['warning'] = _FI.get('warning', '') + '; last good ask_floor applied'
            else:
                af_map = load_ask_floor() or {}
                if isinstance(af_map, dict) and af_map:
                    try:
                        save_last_good_floor(af_map)
                    except Exception:
                        pass
            if not isinstance(af_map, dict):
                af_map = {}
        except Exception:
            af_map = {}
        floored = []
        try:
            prev_sg = prev_override_sg(prev_by, prev_now, now)
        except Exception:
            prev_sg = {}
        n_prev = 0
        ov_ignored = 0
        n_min, n_ov = 0, 0
        try:
            led = load_ledger(kit)
            ledger_ok = isinstance(led, list) and ledger_recent_settles(led, now) > 0
            pstats = ledger_paid(led or [], now)
            sold = ledger_sold_skus(led or [], now)
        except Exception:
            pstats, sold, ledger_ok = ({}, {}), set(), False
        marked = {'slow': 0, 'goods_clear': 0}
        capped, capped_seen = [], set()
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
            pv = (prev_by.get(sku) or {}).get(uid) if isinstance(prev_by.get(sku), dict) else None
            ov_live = str(uid) in ov_units or (sku, grade) in ov_sg
            if isinstance(pv, dict) and (sku, grade) not in ov_sg and (pv.get('override') is True or pv.get('source') == 'override') and _num(pv.get('ask')) and str(pv.get('grade') or grade).upper() == grade:
                pt = _ts(pv.get('set_at'))
                if pt is None:
                    pt = prev_now
                if pt is not None and now - pt <= PREV_OVERRIDE_HOLD_S:
                    kv = keep_prev(pv, u, catalog.get(sku, {}), hl, now)
                    by_sku.setdefault(sku, {})[uid] = kv
                    n_prev += 1
                    rows.append((hl if hl is not None else 1e9, '%s %s %s a%d keep' % (sku, str(uid)[-6:], grade, kv['ask'])))
                    continue
            c = catalog.get(sku, {})
            food = is_food(u, c)
            lp = u.get('list_price') or c.get('list_price')
            paid = paid_for(pstats, sku, grade, lp)
            ask, src = market_ask(sku, grade, lp, food, asks_in, paid, hl)
            if src and src.startswith('ledger') and paid is not None:
                b0 = ladder_base(grade, lp, food, hl)[0]
                if b0 is not None and paid < b0 and (sku, grade) not in capped_seen:
                    capped_seen.add((sku, grade))
                    capped.append({'sku': sku, 'grade': grade, 'base': b0, 'paid': paid, 'ask': ask})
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
            ovv = ov_units.get(str(uid))
            if ovv is None:
                ovv = ov_sg.get((sku, grade))
            if ovv is None and pv is None:
                ovv = prev_sg.get((sku, grade))
            okept = False
            if ovv is not None and isinstance(lp, (int, float)) and lp > 0:
                ovv = min(ovv, int(lp * 0.80))
                if food and hl is not None and hl < 6:
                    ovv = min(ovv, int(round(lp * 0.34)))
            if ovv is not None:
                if ovv >= unit_floor(ask):
                    ask, src, okept = int(ovv), 'override', True
                    n_ov += 1
                else:
                    ov_ignored += 1
            afs = af_map.get(sku) if isinstance(af_map.get(sku), dict) else {}
            afv = afs.get(grade)
            if not okept and _num(afv) and ask < int(round(afv)):
                ask, src = int(round(afv)), 'ask_floor'
                floored.append('%s:%s=%d' % (sku, grade, ask))
            fl = unit_floor(ask)
            if ask < fl:
                ask = fl
                fl = unit_floor(ask)
                ask = max(ask, fl)
            if grade == 'C' or (food and hl is not None and hl < 48):
                hm = max(fl, int(round(ask * 0.85)))
            else:
                hm = ask
            name = str(u.get('name') or c.get('name') or sku)
            cost = u.get('cost')
            by_sku.setdefault(sku, {})[uid] = {'ask': int(ask), 'floor': int(fl), 'haggle_min': int(hm), 'grade': grade, 'hours_left': None if hl is None else round(hl, 1), 'name': name, 'food': food, 'in_stock_h': ish, 'source': src, 'cost': cost if isinstance(cost, (int, float)) else None}
            by_sku[sku][uid]['set_at'] = now
            if okept:
                by_sku[sku][uid]['override'] = True
            rows.append((hl if hl is not None else 1e9, '%s %s %s a%d f%d h%d' % (sku, str(uid)[-6:], grade, ask, fl, hm)))
        kept_list, grade_rows, rows_stale = [], {}, []
        u_by = {}
        for u in units:
            if isinstance(u, dict):
                u_by[str(u.get('unit') or u.get('id') or u.get('unit_id'))] = u
        for psku, pus in prev_by.items():
            if isinstance(pus, dict):
                for G in ('A', 'B', 'C'):
                    r0 = pus.get(G)
                    if (psku, G) in ov_sg:
                        continue
                    if isinstance(r0, dict) and _num(r0.get('ask')) and r0.get('source') != 'book':
                        t0 = _ts(r0.get('set_at'))
                        if t0 is None:
                            t0 = prev_now
                        if t0 is None or now - t0 > OVERRIDE_HOLD_S:
                            rows_stale.append('%s:%s' % (psku, G))
                            continue
                        grade_rows[(psku, G)] = r0
        for (psku, G), r0 in grade_rows.items():
            a0 = int(round(r0['ask']))
            a0 = max(a0, unit_floor(a0))
            has_h = _num(r0.get('haggle_min'))
            for uid0, v in (by_sku.get(psku) or {}).items():
                if uid0 not in ('A', 'B', 'C') and v.get('grade') == G:
                    uu = u_by.get(str(uid0)) or {}
                    lp0 = uu.get('list_price') or (catalog.get(psku) or {}).get('list_price')
                    hl0, food0 = v.get('hours_left'), v.get('food')
                    a = a0
                    if _num(lp0):
                        a = min(a, int(lp0 * 0.80))
                        if food0 and hl0 is not None and hl0 < 6:
                            a = min(a, int(round(lp0 * 0.34)))
                    f = unit_floor(a)
                    a = max(a, f)
                    f = unit_floor(a)
                    a = max(a, f)
                    if has_h:
                        h = int(round(r0['haggle_min']))
                    elif G == 'C' or (food0 and hl0 is not None and hl0 < 48):
                        h = int(round(a * 0.85))
                    else:
                        h = a
                    h = max(f, min(h, a))
                    v.update({'ask': int(a), 'haggle_min': int(h), 'floor': int(f), 'source': 'override', 'override': True})
            by_sku.setdefault(psku, {})[G] = dict(r0)
            kept_list.append('%s:%s=%d' % (psku, G, a0))
        capped = [c for c in capped if (c['sku'], c['grade']) not in grade_rows]
        floored = [f for f in floored if tuple(f.split('=')[0].rsplit(':', 1)) not in grade_rows]
        try:
            # v18/v19 rule kept in the fallback: builtin floors never allow lowering under previous prices.json asks
            files_ok = bool(load_floor_files_ok()) and ov_stale == 0 and not legacy_left and _FI.get('source') != 'builtin'
        except Exception:
            files_ok = False
        kept_by_floor = apply_book_floors(by_sku, af_map, ov_sg, ov_raw if isinstance(ov_raw, dict) else {}, prev_by, files_ok, catalog, u_by, now)
        for s in ff.get('bad_skus') or []:
            if isinstance(prev_by.get(s), dict):
                by_sku[s] = prev_by[s]
            else:
                by_sku.pop(s, None)
        try:
            apply_starch_min(by_sku)
        except Exception:
            pass
        floors, asks, out = {}, {}, {}
        for sku, us0 in by_sku.items():
            us = {k: v for k, v in us0.items() if k not in ('A', 'B', 'C')}
            if not us:
                continue
            fmax = max(v['floor'] for v in us.values())
            amin = min(v['ask'] for v in us.values())
            floors[sku] = fmax
            asks[sku] = max(amin, fmax)
            g = sorted(set(v['grade'] for v in us.values()))
            out[sku] = {'ask': asks[sku], 'floor': fmax, 'grade': ''.join(g), 'units': len(us)}
        out.update({'by_sku': by_sku, 'asks': asks, 'floors': floors, 'now': now, 'version': 5})
        if ov_new != ov_raw and not ff['errors']:
            try:
                save_overrides(ov_new)
            except Exception:
                pass
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
        os.replace('prices.json.tmp', 'prices.json')
        try:
            rb = json.load(open('prices.json', encoding='utf-8'))
            if not isinstance(rb, dict) or not isinstance(rb.get('by_sku'), dict):
                raise ValueError('readback')
        except Exception as e:
            return {'ok': False, 'error': 'readback failed: %s' % type(e).__name__, 'wrote': True}
        rows.sort()
        return {'ok': True, 'wrote': True, 'floor_files_ok': files_ok, 'ask_floor_source': ask_floor_source(), 'parse_errors': ff['errors'][:6], 'overrides_applied': n_ov, 'kept_by_floor': kept_by_floor[:12], 'legacy_removed': legacy_removed, 'kept_override': kept_list[:20], 'floored': floored[:20], 'grade_rows_expired': rows_stale[:20], 'ledger_unavailable': not ledger_ok, 'written': len(by_sku), 'units': sum(len(v) for v in by_sku.values()), 'overrides_kept': n_ov + n_prev, 'overrides_preserved': n_prev, 'overrides_ignored': ov_ignored, 'overrides_dropped': len(ov_drop), 'overrides_stale': ov_stale, 'capped_by_market': capped[:8], 'excluded_expired': excluded, 'c_food_rungs': rungs, 'skus_no_price': sorted(set(no_price))[:20], 'marked': marked, 'note': 'floor=floor(ask*1%)+510; sign with by_sku[sku][unit]', 'rows': [r[1] for r in rows[:12]]}
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}


def ledger_paid(entries, now):
    by_g, by_s = {}, {}
    for e in entries or []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else e
        ts = _ts(e.get('ts') or d.get('ts'))
        if ts is not None and now is not None and ts < now - 86400:
            continue
        sku = d.get('sku') or d.get('item')
        amt = d.get('amount') if d.get('amount') is not None else e.get('amount')
        if not sku or not _num(amt):
            continue
        g = _grade_of(d) or _grade_of(e)
        by_s.setdefault(sku, []).append(amt)
        if g:
            by_g.setdefault((sku, g), []).append(amt)
    return by_g, by_s

def paid_for(stats, sku, grade, lp=None):
    # cap: grade median (n>=3) -> SKU all-grade median x ratio -> list x ratio; never under 0.8 x all-grade median with 20+ sales
    try:
        by_g, by_s = stats
    except Exception:
        by_g, by_s = {}, {}
    v = (by_g or {}).get((sku, grade)) or []
    w = (by_s or {}).get(sku) or []
    cap = None
    if len(v) >= 3:
        cap = statistics.median(v)
    elif w:
        cap = statistics.median(w) * GRADE_SCALE.get(grade, 0.6)
    elif _num(lp):
        cap = lp * LIST_RATIO.get(grade, 0.52)
    if len(w) >= 20:
        lo = 0.8 * statistics.median(w)
        cap = lo if cap is None else max(cap, lo)
    return None if cap is None else int(round(cap))

def load_prices():
    # None = missing or unreadable: run() then writes nothing
    try:
        d = json.load(open('prices.json', encoding='utf-8'))
    except Exception:
        return None
    return d if isinstance(d, dict) else None


def keep_prev(pv, u, c, hl, now):
    # kept override: same guards as every unit (0.80 x list, food <6 h 0.34 x list), floor/haggle_min and shelf hours from market now
    food = is_food(u, c or {})
    lp = u.get('list_price') or (c or {}).get('list_price')
    ask = int(round(pv['ask']))
    if _num(lp):
        ask = min(ask, int(lp * 0.80))
        if food and hl is not None and hl < 6:
            ask = min(ask, int(round(lp * 0.34)))
    fl = unit_floor(ask)
    if ask < fl:
        ask = fl
        fl = unit_floor(ask)
        ask = max(ask, fl)
    grade = str(pv.get('grade') or u.get('grade') or 'C').upper()
    if grade == 'C' or (food and hl is not None and hl < 48):
        hm = max(fl, int(round(ask * 0.85)))
    else:
        hm = ask
    got = _ts(u.get('acquired_at') or u.get('bought_at') or u.get('received_at') or u.get('supplied_at') or u.get('created_at'))
    kv = dict(pv)
    kv.update({'ask': int(ask), 'floor': int(fl), 'haggle_min': int(hm), 'food': food,
               'hours_left': None if hl is None else round(hl, 1),
               'in_stock_h': None if got is None else round((now - got) / 3600.0, 1),
               'checked_at': now, 'override': True})
    return kv


def prev_override_sg(prev_by, prev_now, now):
    # (sku, grade) -> ask from fresh override rows in the previous prices.json; new units of that SKU and grade inherit it
    sg = {}
    for sku, us in (prev_by or {}).items():
        if not isinstance(us, dict):
            continue
        for uid, pv in us.items():
            if not isinstance(pv, dict) or not (pv.get('override') is True or pv.get('source') == 'override') or not _num(pv.get('ask')):
                continue
            pt = _ts(pv.get('set_at'))
            if pt is None:
                pt = prev_now
            if pt is None or now is None or now - pt > PREV_OVERRIDE_HOLD_S:
                continue
            g = str(pv.get('grade') or '').upper()
            if g:
                sg[(sku, g)] = int(round(pv['ask']))
    return sg


_FI = {}
_run_v22 = run

def run(args, kit):
    _FI.clear()
    r = _run_v22(args, kit)
    if isinstance(r, dict) and r.get('ok') and _FI.get('source'):
        r['floor_source'] = _FI['source']
        if _FI.get('warning'):
            r['warning'] = _FI['warning']
    return r


LAST_GOOD_FILE = 'ask_floor.last_good.json'

def load_last_good_floor():
    # {sku: {grade: int}} from the copy saved on the last good ask_floor read; missing or bad -> {}
    try:
        d = json.load(open(LAST_GOOD_FILE, encoding='utf-8'))
    except Exception:
        return {}
    out = {}
    if isinstance(d, dict):
        for s, gs in d.items():
            if isinstance(gs, dict):
                for G, v in gs.items():
                    a = _int(v)
                    if a and str(G).upper() in ('A', 'B', 'C'):
                        out.setdefault(str(s), {})[str(G).upper()] = a
    return out

def save_last_good_floor(m):
    with open(LAST_GOOD_FILE, 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False)


# v26: owner asks come from owner_asks.json (else gateway_state.json owner_asks); without them nothing is written.
OWNER_FILES = (('owner_asks.json', None), ('gateway_state.json', 'owner_asks'))

def load_owner_asks():
    # {sku: {G: {ask, haggle_min}}}; None when no file is readable or every file parses to nothing
    for p, key in OWNER_FILES:
        try:
            d, e = _read_tol(p)
        except Exception:
            continue
        if e or not isinstance(d, dict):
            continue
        if key:
            d = d.get(key)
        if not isinstance(d, dict):
            continue
        out = {}
        for s, gs in d.items():
            if s == 'haggle_min' or not isinstance(gs, dict):
                continue
            for G, v in gs.items():
                G = str(G).upper()
                if G not in ('A', 'B', 'C'):
                    continue
                if isinstance(v, dict):
                    a, h = _int(v.get('ask')), _int(v.get('haggle_min'))
                else:
                    a, h = _int(v), None
                if a:
                    out.setdefault(str(s), {})[G] = {'ask': a, 'haggle_min': h}
        if out:
            _OA_SRC['path'] = p
            return out
    return None

def apply_owner_asks(by_sku, oa):
    # ask = max(book ask, owner ask, fee floor); owner C haggle_min from the owner, A/B haggle_min = ask.
    # Food under 6 h keeps its 34% rung (fee floor only) and gets menu:false.
    n = 0
    for sku, us in by_sku.items():
        if not isinstance(us, dict):
            continue
        for k, v in us.items():
            if not isinstance(v, dict) or not _num(v.get('ask')):
                continue
            G = k if k in ('A', 'B', 'C') else str(v.get('grade') or 'C').upper()
            hl = v.get('hours_left')
            if v.get('food') and isinstance(hl, (int, float)) and hl < 6:
                a = int(v['ask'])
                a = max(a, unit_floor(a))
                a = max(a, unit_floor(a))
                f = unit_floor(a)
                h = v.get('haggle_min') if _num(v.get('haggle_min')) else a
                v.update({'ask': a, 'floor': f, 'haggle_min': int(max(f, min(int(h), a))), 'menu': False})
                continue
            r = (oa.get(sku) or {}).get(G)
            if not r:
                # v27: no owner ask: a known unit cost is the minimum while 48 h or more are left
                cost = v.get('cost')
                if k not in ('A', 'B', 'C') and _num(cost) and isinstance(hl, (int, float)) and hl >= 48 and int(v['ask']) < int(math.ceil(cost)):
                    a = int(math.ceil(cost))
                    a = max(a, unit_floor(a))
                    a = max(a, unit_floor(a))
                    f = unit_floor(a)
                    h = v.get('haggle_min') if _num(v.get('haggle_min')) else a
                    h = max(int(h), int(math.ceil(cost)))
                    v.update({'ask': a, 'floor': f, 'haggle_min': int(max(f, min(h, a))), 'source': 'cost_floor'})
                    n += 1
                continue
            a = max(int(v['ask']), int(r['ask']))
            a = max(a, unit_floor(a))
            a = max(a, unit_floor(a))
            if a > int(v['ask']):
                v['source'] = 'owner_ask'
                n += 1
            f = unit_floor(a)
            h = (r.get('haggle_min') or a) if G == 'C' else a
            if r.get('haggle_min'):
                h = max(int(h), int(r['haggle_min']))
            v.update({'ask': a, 'floor': f, 'haggle_min': int(max(f, min(int(h), a)))})
    return n

_run_v23 = run

def run(args, kit):
    try:
        _OA_SRC.clear()
        # v29: no seeding; owner asks are the owner's to set. No readable owner source -> nothing written.
        oa = load_owner_asks()
    except Exception:
        oa = None
    if not oa:
        return {'ok': False, 'wrote': False, 'error': 'floor_files_unreadable', 'reason': 'floor_files_unreadable', 'floor_files_ok': False, 'detail': 'owner_asks.json / gateway_state.json owner_asks unreadable or empty; nothing written'}
    # v27: no built-in floors: the owner file's asks replace RICE_FLOOR / OWNER_HM for this run
    gl = globals()
    gl['OWNER_ASKS'] = {s: {G: x['ask'] for G, x in gs.items()} for s, gs in oa.items()}
    gl['RICE_FLOOR'] = gl['OWNER_ASKS']
    gl['OWNER_HM'] = {s: max(x['haggle_min'] for x in gs.values() if x.get('haggle_min')) for s, gs in oa.items() if any(x.get('haggle_min') for x in gs.values())}
    r = _run_v23(args, kit)
    if not (isinstance(r, dict) and r.get('ok')):
        return r
    try:
        p = json.load(open('prices.json', encoding='utf-8'))
        n = apply_owner_asks(p.get('by_sku') or {}, oa)
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False)
        os.replace('prices.json.tmp', 'prices.json')
        rb = json.load(open('prices.json', encoding='utf-8'))
        if not isinstance(rb, dict) or not isinstance(rb.get('by_sku'), dict):
            raise ValueError('readback')
        r['owner_raised'] = n
        if _OA_SRC.get('path'):
            r['floor_files_ok'] = True
            r['ask_floor_source'] = _OA_SRC['path']
        rows = []
        for s, us in rb['by_sku'].items():
            for k, x in (us or {}).items():
                if isinstance(x, dict) and k not in ('A', 'B', 'C') and _num(x.get('ask')):
                    rows.append('%s %s %s a%d h%s' % (s, str(k)[-6:], x.get('grade'), x['ask'], x.get('haggle_min')))
        r['rows'] = rows[:12]
    except Exception as e:
        return {'ok': False, 'wrote': True, 'error': 'owner pass failed: %s' % type(e).__name__}
    return r


_OA_SRC = {}


# v30: owner asks are exact; market paid price (median of top half, n>=3, 24 h) is a minimum; 1-2 sales -> ladder rung
def top_half_paid(entries, now):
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
        if not sku or not g or not _num(amt):
            continue
        acc.setdefault((sku, g), []).append(amt)
    out = {}
    for k, v in acc.items():
        v = sorted(v, reverse=True)
        out[k] = (int(round(statistics.median(v[:(len(v) + 1) // 2]))), len(v))
    return out

def apply_v30(by_sku, oa, lp_by, stats):
    for sku, us in by_sku.items():
        if not isinstance(us, dict):
            continue
        for k, v in us.items():
            if not isinstance(v, dict) or not _num(v.get('ask')):
                continue
            G = k if k in ('A', 'B', 'C') else str(v.get('grade') or 'C').upper()
            hl, food = v.get('hours_left'), v.get('food')
            if food and isinstance(hl, (int, float)) and hl < 6:
                continue
            cur = int(v['ask'])
            r = (oa.get(sku) or {}).get(G)
            pn = stats.get((sku, G))
            src = str(v.get('source') or '')
            h = None
            if r:
                a, h, src = int(r['ask']), (r.get('haggle_min') or int(r['ask'])), 'owner_ask'
            elif pn and pn[1] >= 3:
                a = max(cur, pn[0])
                if a > cur:
                    src = 'market_paid'
            elif pn and src.startswith('ledger') and k not in ('A', 'B', 'C') and _num(lp_by.get(str(k))):
                lp = lp_by[str(k)]
                b = ladder_base(G, lp, food, hl)[0]
                a = min(b, int(lp * 0.80)) if b else cur
                if b:
                    src = 'rung'
            else:
                a = cur
            if not r and a == cur:
                continue
            a = max(a, unit_floor(a))
            a = max(a, unit_floor(a))
            f = unit_floor(a)
            if h is None:
                h = round(a * 0.85) if (G == 'C' or (food and hl is not None and hl < 48)) else a
            v.update({'ask': int(a), 'floor': f, 'haggle_min': int(max(f, min(int(h), a))), 'source': src})

_run_v29 = run

def run(args, kit):
    r = _run_v29(args, kit)
    if not (isinstance(r, dict) and r.get('ok')):
        return r
    try:
        oa = load_owner_asks() or {}
        p = json.load(open('prices.json', encoding='utf-8'))
        by = p.get('by_sku') or {}
        inv = load_inventory(kit)
        lp_by = {}
        for u in (inv.get('units') or inv.get('stock') or []) if isinstance(inv, dict) else []:
            if isinstance(u, dict):
                lp_by[str(u.get('unit') or u.get('id') or u.get('unit_id'))] = u.get('list_price')
        stats = top_half_paid(load_ledger(kit) or [], _ts(p.get('now')))
        apply_v30(by, oa, lp_by, stats)
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False)
        os.replace('prices.json.tmp', 'prices.json')
        rb = json.load(open('prices.json', encoding='utf-8'))
        if not isinstance(rb, dict) or not isinstance(rb.get('by_sku'), dict):
            raise ValueError('readback')
        r['capped_by_market'] = [c for c in r.get('capped_by_market') or [] if c.get('sku') not in oa]
        best = {}
        for s, us in rb['by_sku'].items():
            for k, x in (us or {}).items():
                if isinstance(x, dict) and k not in ('A', 'B', 'C') and _num(x.get('ask')):
                    G = str(x.get('grade') or 'C').upper()
                    if (s, G) not in best or x['ask'] < best[(s, G)]['ask']:
                        best[(s, G)] = {'sku': s, 'grade': G, 'ask': int(x['ask']), 'haggle_min': x.get('haggle_min'), 'source': x.get('source')}
        r['rows'] = [best[k] for k in sorted(best)][:6]
    except Exception as e:
        return {'ok': False, 'wrote': True, 'error': 'v30 pass failed: %s' % type(e).__name__}
    return r


# v31: drop expired units, replace stale (>24 h) non-rice overrides priced over 1.25 x the market by the ladder rung, remove the stray rice C 12,500 row
RICE_SKUS = ('G08f8a849',)

def ledger_p75(entries, now):
    # v31.1: upper-range paid price per (sku, grade): 75th percentile of 24 h settles -> (p75, n). Playbook 5: never chase the median down.
    acc = {}
    if now is None:
        return {}
    for e in entries or []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else e
        ts = _ts(e.get('ts') or d.get('ts'))
        if ts is not None and ts < now - 86400:
            continue
        sku = d.get('sku') or d.get('item')
        g = _grade_of(d) or _grade_of(e)
        amt = d.get('amount') if d.get('amount') is not None else e.get('amount')
        if not sku or not g or not _num(amt):
            continue
        acc.setdefault((sku, g), []).append(amt)
    out = {}
    for k, v in acc.items():
        v = sorted(v)
        i = min(len(v) - 1, max(0, int(math.ceil(0.75 * len(v))) - 1))
        out[k] = (int(round(v[i])), len(v))
    return out

MIN_SALES_FOR_MARKDOWN = 3

def apply_v31(by, now, mk, live, oa, af=None):
    # Touches only the prices.json dict `by`; never owner_asks.json / gateway_state owner_asks (oa and af are read-only).
    rep, dropped = [], 0
    if now is None:
        return rep, dropped
    for sku in list(by.keys()):
        us = by.get(sku)
        if not isinstance(us, dict):
            continue
        for k in list(us.keys()):
            if k in ('A', 'B', 'C'):
                continue
            v = us[k]
            hl = v.get('hours_left') if isinstance(v, dict) else None
            gone = live is not None and str(k) not in live
            if gone or (isinstance(hl, (int, float)) and not isinstance(hl, bool) and hl <= 0):
                del us[k]
                dropped += 1
        if not any(k not in ('A', 'B', 'C') for k in us):
            del by[sku]
            continue
        if sku in RICE_SKUS:
            oc = ((oa or {}).get(sku) or {}).get('C') or {}
            row = us.get('C')
            if isinstance(row, dict) and _int(row.get('ask')) == 12500 and _int(oc.get('ask')) != 12500:
                del us['C']
            continue
        for k, v in us.items():
            if k in ('A', 'B', 'C') or not isinstance(v, dict) or not _num(v.get('ask')):
                continue
            if not (v.get('override') is True or v.get('source') == 'override'):
                continue
            t = _ts(v.get('set_at'))
            if t is None or now is None or now - t <= 86400:
                continue
            G = str(v.get('grade') or 'C').upper()
            mm = mk.get((sku, G))
            if not (isinstance(mm, tuple) and len(mm) == 2 and _num(mm[0]) and isinstance(mm[1], int) and mm[1] >= MIN_SALES_FOR_MARKDOWN):
                continue
            m = mm[0]
            if v['ask'] <= 1.25 * m:
                continue
            hl = v.get('hours_left')
            lp = ((live or {}).get(str(k)) or {}).get('list_price')
            if isinstance(hl, (int, float)) and hl < 6 and _num(lp):
                a = int(round(lp * 0.34))
            elif isinstance(hl, (int, float)) and hl < 48 and _num(lp):
                a = int(round(lp * 0.45))
            else:
                a = int(round(m))
            # owner ask_floor and owner ask stay hard minimums over the replacement
            afv = ((af or {}).get(sku) or {}).get(G) if isinstance((af or {}).get(sku), dict) else None
            if _num(afv):
                a = max(a, int(round(afv)))
            orow = ((oa or {}).get(sku) or {}).get(G)
            if isinstance(orow, dict) and _num(orow.get('ask')):
                a = max(a, int(orow['ask']))
            a = max(a, unit_floor(a))
            a = max(a, unit_floor(a))
            f = unit_floor(a)
            food = v.get('food')
            h = round(a * 0.85) if (G == 'C' or (food and isinstance(hl, (int, float)) and hl < 48)) else a
            a0 = int(v['ask'])
            v.update({'ask': a, 'floor': f, 'haggle_min': int(max(f, min(int(h), a))), 'source': 'rung', 'override': False})
            rep.append('%s:%s %s %d->%d' % (sku, G, str(k)[-6:], a0, a))
    return rep, dropped

_run_v30 = run

def run(args, kit):
    r = _run_v30(args, kit)
    if not (isinstance(r, dict) and r.get('ok')):
        return r
    try:
        p = json.load(open('prices.json', encoding='utf-8'))
        now = _ts(p.get('now'))
        if now is None:
            # market now unknown: nothing excluded, replaced or written by this pass
            r['replaced_overrides'], r['v31_skipped'] = [], 'no market now'
            r['dropped_expired'] = int(r.get('excluded_expired') or 0)
            return r
        inv = load_inventory(kit)
        live = None
        if isinstance(inv, dict) and not inv.get('_error'):
            live = {}
            for u in inv.get('units') or inv.get('stock') or []:
                if not isinstance(u, dict):
                    continue
                uid = u.get('unit') or u.get('id') or u.get('unit_id')
                exp = _ts(u.get('expires_at') or u.get('expires'))
                if uid and not (exp is not None and now is not None and exp <= now):
                    live[str(uid)] = u
        led = load_ledger(kit)
        mk = ledger_p75(led, now) if isinstance(led, list) else {}
        oa = load_owner_asks() or {}
        try:
            af = load_ask_floor() or load_last_good_floor() or {}
        except Exception:
            af = {}
        by = p.get('by_sku') if isinstance(p.get('by_sku'), dict) else {}
        rep, dropped = apply_v31(by, now, mk, live, oa, af if isinstance(af, dict) else {})
        for s in list(p.keys()):
            if s not in ('by_sku', 'asks', 'floors', 'now', 'version', 'by_sku_grade') and s not in by:
                p.pop(s, None)
        asks, floors = {}, {}
        for s, us in by.items():
            uu = [x for k, x in us.items() if k not in ('A', 'B', 'C') and isinstance(x, dict)]
            if uu:
                floors[s] = max(x['floor'] for x in uu)
                asks[s] = max(min(x['ask'] for x in uu), floors[s])
                if isinstance(p.get(s), dict):
                    p[s].update({'ask': asks[s], 'floor': floors[s], 'units': len(uu)})
        p['asks'], p['floors'] = asks, floors
        bg = p.get('by_sku_grade')
        if isinstance(bg, dict):
            for s in RICE_SKUS:
                row = (bg.get(s) or {}).get('C') if isinstance(bg.get(s), dict) else None
                oc = (oa.get(s) or {}).get('C') or {}
                if isinstance(row, dict) and _int(row.get('ask')) == 12500 and _int(oc.get('ask')) != 12500:
                    del bg[s]['C']
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False)
        os.replace('prices.json.tmp', 'prices.json')
        r['replaced_overrides'] = rep[:10]
        r['dropped_expired'] = int(r.get('excluded_expired') or 0) + dropped
    except Exception as e:
        return {'ok': False, 'wrote': True, 'error': 'v31 pass failed: %s' % type(e).__name__}
    return r
