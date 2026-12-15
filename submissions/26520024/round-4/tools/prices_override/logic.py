import json, math, os, copy
import httpx

PRICES = 'prices.json'
ASK_FLOOR = 'ask_floor.json'
RICE = 'G08f8a849'
RICE_FLOORS = {'A': 18300, 'B': 17900, 'C': 12500}


def load_prices():
    if not os.path.exists(PRICES):
        return {}
    with open(PRICES, 'r', encoding='utf-8') as f:
        d = json.load(f)
    return d if isinstance(d, dict) else {}


def save_prices(book):
    tmp = json.dumps(book, ensure_ascii=False, indent=1)
    with open(PRICES, 'w', encoding='utf-8') as f:
        f.write(tmp)


def load_ask_floor():
    if not os.path.exists(ASK_FLOOR):
        return {}
    with open(ASK_FLOOR, 'r', encoding='utf-8') as f:
        d = json.load(f)
    return d if isinstance(d, dict) else {}


def load_inventory(kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory',
                  headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError('inventory HTTP %s: %s' % (r.status_code, r.text[:200]))
    return r.json()


def inv_units(body):
    if isinstance(body, list):
        lst = body
    elif isinstance(body, dict):
        lst = None
        for k in ('units', 'inventory', 'stock', 'items'):
            if isinstance(body.get(k), list):
                lst = body[k]
                break
        if lst is None:
            lst = []
    else:
        lst = []
    out = []
    for u in lst:
        if not isinstance(u, dict):
            continue
        sku = u.get('sku') or u.get('item') or u.get('sku_id')
        uid = u.get('unit') or u.get('unit_id') or u.get('id')
        g = u.get('grade')
        if sku and uid and g:
            out.append((str(sku), str(uid), str(g).upper()))
    return out


def floor_of(ask):
    return math.floor(ask * 0.01) + 510


def state_floor(af, sku, grade):
    row = af.get(sku) if isinstance(af, dict) else None
    v = None
    if isinstance(row, dict):
        v = row.get(grade)
        if isinstance(v, dict):
            v = v.get('ask_floor', v.get('ask'))
    elif isinstance(af.get('%s:%s' % (sku, grade)) if isinstance(af, dict) else None, (int, float)):
        v = af.get('%s:%s' % (sku, grade))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    if sku == RICE:
        return RICE_FLOORS.get(grade, 0)
    return 0


def lookup_ask(book, sku, unit, grade):
    """Handler lookup: per-unit row first, then by_sku_grade[sku][grade]."""
    e = ((book.get('by_sku') or {}).get(sku) or {}).get(unit)
    if isinstance(e, dict) and isinstance(e.get('ask'), int):
        return {'ask': e['ask'], 'haggle_min': e.get('haggle_min', e['ask']), 'source': 'unit'}
    d = ((book.get('by_sku_grade') or {}).get(sku) or {}).get(str(grade).upper())
    if isinstance(d, dict) and isinstance(d.get('ask'), int):
        return {'ask': d['ask'], 'haggle_min': d.get('haggle_min', d['ask']), 'source': 'default'}
    return None


def run(args, kit):
    try:
        args = args or {}
        ovs = args.get('overrides')
        if ovs is None:
            ovs = args.get('rows')
        remove = args.get('remove') or []
        if not isinstance(remove, list):
            remove = []
        if (not isinstance(ovs, list) or not ovs) and not remove:
            return {'ok': False, 'error': 'overrides must be a non-empty list of {sku, grade, ask, haggle_min?}'}
        ovs = ovs if isinstance(ovs, list) else []
        try:
            book = load_prices()
        except Exception as e:
            return {'ok': False, 'error': 'prices.json unreadable: %s' % e}
        try:
            af = load_ask_floor()
        except Exception:
            af = {}
        try:
            units = inv_units(load_inventory(kit))
        except Exception as e:
            return {'ok': False, 'error': 'inventory: %s' % e}
        held = set(u[0] for u in units)
        by_sku = book.get('by_sku')
        if not isinstance(by_sku, dict):
            by_sku = {}
            book['by_sku'] = by_sku
        dflt = book.get('by_sku_grade')
        if not isinstance(dflt, dict):
            dflt = {}
            book['by_sku_grade'] = dflt
        changed, defaults, rejected, removed = [], [], [], []
        for s in remove:
            s = str(s)
            if s in held:
                rejected.append({'sku': s, 'reason': 'remove refused: still held'})
                continue
            hit = False
            if s in by_sku:
                del by_sku[s]; hit = True
            if s in dflt:
                del dflt[s]; hit = True
            if hit:
                removed.append(s)
        for ov in ovs:
            if not isinstance(ov, dict):
                rejected.append({'entry': str(ov)[:60], 'reason': 'not an object'})
                continue
            sku = ov.get('sku')
            grade = str(ov.get('grade') or '').upper()
            ask = ov.get('ask')
            if not isinstance(sku, str) or not sku or grade not in ('A', 'B', 'C'):
                rejected.append({'sku': sku, 'grade': grade, 'reason': 'bad sku or grade'})
                continue
            if isinstance(ask, bool) or not isinstance(ask, (int, float)) or ask != int(ask) or ask <= 0:
                rejected.append({'sku': sku, 'grade': grade, 'reason': 'ask must be a positive int'})
                continue
            ask = int(ask)
            fl = floor_of(ask)
            sf = state_floor(af, sku, grade)
            if ask < fl:
                rejected.append({'sku': sku, 'grade': grade, 'reason': 'ask %d below floor %d' % (ask, fl)})
                continue
            if ask < sf:
                rejected.append({'sku': sku, 'grade': grade, 'reason': 'ask %d below ask_floor %d' % (ask, sf)})
                continue
            low = max(fl, sf)
            hm = ov.get('haggle_min')
            if hm is not None:
                if isinstance(hm, bool) or not isinstance(hm, (int, float)) or hm != int(hm):
                    rejected.append({'sku': sku, 'grade': grade, 'reason': 'haggle_min must be an int'})
                    continue
                hm = int(hm)
                if hm < low or hm > ask:
                    rejected.append({'sku': sku, 'grade': grade,
                                     'reason': 'haggle_min %d outside %d..%d' % (hm, low, ask)})
                    continue
            else:
                hm = max(low, int(round(ask * 0.85))) if grade == 'C' else ask
            dflt.setdefault(sku, {})
            if not isinstance(dflt[sku], dict):
                dflt[sku] = {}
            dflt[sku][grade] = {'ask': ask, 'haggle_min': hm}
            defaults.append({'sku': sku, 'grade': grade, 'ask': ask, 'haggle_min': hm,
                             'status': 'default_set'})
            hits = [u for u in units if u[0] == sku and u[2] == grade]
            if not hits:
                continue
            entries = by_sku.get(sku)
            if not isinstance(entries, dict):
                entries = {}
                by_sku[sku] = entries
            for _, uid, g in hits:
                e = entries.get(uid)
                if not isinstance(e, dict):
                    e = {'grade': g}
                    entries[uid] = e
                e['ask'] = ask
                e['floor'] = fl
                e['grade'] = g
                if 'haggle_min' in e or ov.get('haggle_min') is not None:
                    e['haggle_min'] = hm
                changed.append({'sku': sku, 'unit': uid, 'grade': g, 'ask': ask})
        wrote = copy.deepcopy(book)
        readback, rb_ok = None, None
        if changed or defaults or removed:
            try:
                save_prices(book)
            except Exception as e:
                return {'ok': False, 'error': 'write prices.json: %s' % e, 'changed_count': 0}
            try:
                rb = load_prices()
                skus = set(d['sku'] for d in defaults) | set(c['sku'] for c in changed)
                readback = {'by_sku_grade': {s: (rb.get('by_sku_grade') or {}).get(s) for s in skus},
                            'units': {c['unit']: ((rb.get('by_sku') or {}).get(c['sku']) or {}).get(c['unit'], {}).get('ask')
                                      for c in changed[:30]}}
                rb_ok = (rb.get('by_sku_grade') == wrote.get('by_sku_grade')
                         and rb.get('by_sku') == wrote.get('by_sku'))
            except Exception as e:
                readback = {'error': 'readback: %s' % e}
                rb_ok = False
        return {'ok': bool(changed or defaults or removed) and rb_ok is not False,
                'changed_count': len(changed), 'defaults_set': defaults[:20],
                'rejected': rejected[:20], 'removed': removed, 'readback_ok': rb_ok,
                'readback': readback, 'changed': changed[:30]}
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: %s' % e}
