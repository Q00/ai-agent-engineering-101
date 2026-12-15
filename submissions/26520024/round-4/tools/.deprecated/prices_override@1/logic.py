import json, math, os
import httpx

PRICES = 'prices.json'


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


def run(args, kit):
    try:
        ovs = (args or {}).get('overrides')
        if not isinstance(ovs, list) or not ovs:
            return {'ok': False, 'error': 'overrides must be a non-empty list of {sku, grade, ask}'}
        try:
            book = load_prices()
        except Exception as e:
            return {'ok': False, 'error': 'prices.json unreadable: %s' % e}
        try:
            units = inv_units(load_inventory(kit))
        except Exception as e:
            return {'ok': False, 'error': 'inventory: %s' % e}
        by_sku = book.get('by_sku')
        if not isinstance(by_sku, dict):
            by_sku = {}
            book['by_sku'] = by_sku
        changed, skipped = [], []
        for ov in ovs:
            if not isinstance(ov, dict):
                skipped.append({'entry': str(ov)[:60], 'reason': 'not an object'})
                continue
            sku = ov.get('sku')
            grade = str(ov.get('grade') or '').upper()
            ask = ov.get('ask')
            if not isinstance(sku, str) or grade not in ('A', 'B', 'C'):
                skipped.append({'sku': sku, 'grade': grade, 'reason': 'bad sku or grade'})
                continue
            if isinstance(ask, bool) or not isinstance(ask, (int, float)) or ask != int(ask) or ask <= 0:
                skipped.append({'sku': sku, 'grade': grade, 'reason': 'ask must be a positive int'})
                continue
            ask = int(ask)
            fl = floor_of(ask)
            if ask < fl:
                skipped.append({'sku': sku, 'grade': grade, 'reason': 'ask %d below floor %d' % (ask, fl)})
                continue
            hits = [u for u in units if u[0] == sku and u[2] == grade]
            if not hits:
                skipped.append({'sku': sku, 'grade': grade, 'reason': 'no unit of this grade in stock now'})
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
                if 'haggle_min' in e:
                    e['haggle_min'] = max(fl, int(round(ask * 0.85))) if g == 'C' else ask
                changed.append({'sku': sku, 'unit': uid, 'grade': g, 'ask': ask})
        if changed:
            try:
                save_prices(book)
            except Exception as e:
                return {'ok': False, 'error': 'write prices.json: %s' % e, 'changed_count': 0}
        return {'ok': bool(changed), 'changed_count': len(changed), 'changed': changed[:40],
                'skipped': skipped[:20]}
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: %s' % e}
