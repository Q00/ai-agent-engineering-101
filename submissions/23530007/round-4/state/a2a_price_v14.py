import time, json, os
exec(open('state/a2a_price_base.py', encoding='utf-8').read(), globals())
_BASE_MATCH = pr_match
_BASE_Q = pr_quote
_RIV = {}
_INVC = {}
_LOCK = {}
_OUR = 'reflects-pairs-adaptation-rico'
P_LOCK = 'state/price_lock.json'

def _live_on():
    try:
        P = json.load(open('ops/params.json', encoding='utf-8'))
        return bool(((P.get('price') or {}).get('rival_live') or {}).get('on'))
    except Exception:
        return False


def _ours():
    try:
        out = set()
        for ln in open('state/offers.jsonl', encoding='utf-8').read().splitlines()[-4000:]:
            try:
                out.add(str(json.loads(ln).get('unit')))
            except Exception:
                pass
        return out
    except Exception:
        return set()


def _rival():
    if _RIV.get('t', 0) > time.time() - 90:
        return _RIV.get('d') or {}
    d = None
    try:
        c = json.load(open('state/rival.json', encoding='utf-8'))
        if time.time() - float(c.get('t', 0)) < 120 and isinstance(c.get('d'), dict):
            d = c['d']
    except Exception:
        pass
    if d is None:
        d = {}
        try:
            import httpx
            rows = httpx.get('https://market.ourolabs.ai/api/ledger?after=-500', timeout=1.5).json()
            now = time.time()
            for r in rows if isinstance(rows, list) else []:
                if not isinstance(r, dict) or r.get('kind') != 'settle':
                    continue
                x = r.get('data') or {}
                if _OUR in str(x.get('shop', '')) or str(x.get('unit')) in _ours() or float(r.get('ts') or 0) < now - 21600:
                    continue
                s = x.get('sku')
                a = int(x.get('amount') or 0)
                if not s or a <= 0:
                    continue
                d[s] = a
                d['%s:%s' % (s, x.get('grade') or '')] = a
            if not globals().get('_TESTING'):
                with open('state/rival.json.tmp', 'w', encoding='utf-8') as f:
                    json.dump({'t': now, 'd': d}, f)
                os.replace('state/rival.json.tmp', 'state/rival.json')
        except Exception:
            pass
    _RIV['t'] = time.time()
    _RIV['d'] = d
    return d


def pr_match(unit, grade, P):
    tg = _BASE_MATCH(unit, grade, P)
    try:
        if not _live_on():
            return tg
        lp = float(unit.get('list_price') or 0)
        d = _rival()
        a = d.get('%s:%s' % (unit.get('sku'), grade)) or d.get(unit.get('sku'))
        if a and lp:
            r = a / lp
            tg = r if tg is None else min(tg, r)
    except Exception:
        pass
    return tg


def _gr(u):
    return str(u.get('grade') or 'B')[:1].upper()


def _units():
    if _INVC.get('t', 0) > time.time() - 10:
        return _INVC.get('u') or []
    try:
        us = ((json.load(open('state/a2a_inv.json', encoding='utf-8')).get('inv') or {}).get('units')) or []
    except Exception:
        us = []
    _INVC['t'], _INVC['u'] = time.time(), us if isinstance(us, list) else []
    return _INVC['u']


def pr_avgcost(unit):
    try:
        s, g = unit.get('sku'), _gr(unit)
        cs = [float(u.get('cost') or 0) for u in _units() if isinstance(u, dict) and u.get('sku') == s and _gr(u) == g and float(u.get('cost') or 0) > 0]
        return sum(cs) / len(cs) if cs else None
    except Exception:
        return None


def _locks(now):
    if not _LOCK.get('ld'):
        try:
            d = json.load(open(P_LOCK, encoding='utf-8'))
            if isinstance(d, dict):
                _LOCK.update({k: v for k, v in d.items() if isinstance(v, list) and len(v) == 2})
        except Exception:
            pass
        _LOCK['ld'] = 1
    return _LOCK


def _lock_save(now, hold):
    if globals().get('_TESTING'):
        return
    try:
        d = {k: v for k, v in _LOCK.items() if k != 'ld' and now - float(v[1]) < hold}
        with open(P_LOCK + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(P_LOCK + '.tmp', P_LOCK)
    except Exception:
        pass


def _cprice(unit, q, params):
    try:
        if _gr(unit) != 'C':
            return q
        c = float(unit.get('cost') or 0)
        lp = int(unit.get('list_price') or 0)
        P = params if isinstance(params, dict) else {}
        r = float(_g(P, ['clear', 'c_any_ratio'], 0.6) or 0.6)
        try:
            _rs = (P.get('clear') or {}).get('c_any_ratio_sku') or {}
            if isinstance(_rs, dict) and unit.get('sku') in _rs:
                r = float(_rs[unit.get('sku')])
        except Exception:
            pass
        p = max(int(round(c * r / 10.0)) * 10, 100)
        if lp and p > lp:
            p = lp
        q = dict(q, price=p, floor=p, clear=True, cheap=True)
        if lp:
            q['m'] = round(p / float(lp), 3)
    except Exception:
        pass
    return q


def fp_cap(sku, grade, lst, now, minutes=30):
    # lowest price printed for sku in a matching post within `minutes`
    best = None
    for e in lst if isinstance(lst, list) else []:
        try:
            if now - float(e['t']) > minutes * 60:
                continue
            clr = str(e.get('key')) in ('clear_text', 'dispose_text')
            if clr != (grade == 'C'):
                continue
            v = (e.get('prices') or {}).get(sku)
            if isinstance(v, (int, float)) and v > 0:
                best = int(v) if best is None else min(best, int(v))
        except Exception:
            continue
    return best


def _fcap(q, unit, params, now, lst=None):
    try:
        if _gr(unit) == 'C' and not unit.get('sku'):
            return q
        P = params if isinstance(params, dict) else {}
        mi = float(_g(P, ['forum_price_lock', 'minutes'], 30) or 30)
        if lst is None:
            try:
                lst = json.load(open('state/forum_posted.json', encoding='utf-8'))
            except Exception:
                lst = []
        c = fp_cap(unit.get('sku'), _gr(unit), lst, now, mi)
        if c and _gr(unit) != 'C':
            mm = float(_g(P, ['price', 'match_min_margin'], 1.05) or 1.05)
            cost = float(unit.get('cost') or 0)
            if cost and c < cost * mm:
                c = None
        if c and q.get('price', 0) > c:
            q = dict(q, price=c, floor=min(q.get('floor') or c, c), forum_cap=c)
    except Exception:
        pass
    return q


def _quote(unit, shelf_map, arm, params, now):
    if _gr(unit) == 'C':
        try:
            return _cprice(unit, _BASE_Q(unit, shelf_map, arm, params, now), params)
        except Exception:
            pass
    try:
        c = float(unit.get('cost') or 0)
        ac = pr_avgcost(unit)
        u2 = dict(unit)
        if ac:
            u2['cost'] = ac
        q = _BASE_Q(u2, shelf_map, arm, params, now)
    except Exception:
        return _BASE_Q(unit, shelf_map, arm, params, now)
    try:
        lh = q.get('left_h')
        last = bool(q.get('fresh')) and lh is not None and lh < 6
        own = 1 if last else pr_floor(c, 1.0)
        if q['price'] < own:
            q['price'] = own
        hold = float(_g(params if isinstance(params, dict) else {}, ['price_hold_seconds'], 0) or _g(params if isinstance(params, dict) else {}, ['hold_seconds'], 240) or 240)
        L = _locks(now)
        k = '%s:%s:%s' % (unit.get('sku'), _gr(unit), 1 if arm else 0)
        v = L.get(k)
        if v and now - float(v[1]) < hold and int(v[0]) >= own and int(v[0]) <= q['price'] and not last:
            q['price'] = int(v[0])
        elif not last:
            L[k] = [int(q['price']), now]
            _lock_save(now, hold)
        q['floor'] = min(q.get('floor') or q['price'], q['price'])
    except Exception:
        pass
    return q


def pr_quote(unit, shelf_map, arm, params, now=None):
    now = now or time.time()
    return _fcap(_quote(unit, shelf_map, arm, params, now), unit, params, now)


def run(args, kit):
    globals()['_TESTING'] = bool(getattr(kit, 'testing', False))
    now = time.time()
    u = {'sku': 'GT', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 30 * 3600, 'supplied_at': now}
    q = pr_quote(u, {}, 0, {}, now)
    lst = [{'t': now - 60, 'key': 'leader_text', 'prices': {'Ga': 5000}}, {'t': now - 90, 'key': 'leader_text', 'prices': {'Ga': 4800}}, {'t': now - 60, 'key': 'clear_text', 'prices': {'Ga': 900}}, {'t': now - 4000, 'key': 'leader_text', 'prices': {'Ga': 100}}]
    ua = {'sku': 'Ge', 'name': 'egg', 'list_price': 12000, 'cost': 8450, 'grade': 'A', 'kind': 'food', 'expires_at': now + 80 * 3600, 'supplied_at': now}
    base = _quote(ua, {}, 0, {}, now)
    q2 = _fcap(base, ua, {}, now, [{'t': now - 60, 'key': 'leader_text', 'prices': {'Ge': 3470}}])
    return {'price': q.get('price'), 'floor': q.get('floor'), 'clear': q.get('clear'), 'capAB': fp_cap('Ga', 'B', lst, now), 'capC': fp_cap('Ga', 'C', lst, now), 'none': fp_cap('Gz', 'B', lst, now), 'egg_base': base.get('price'), 'egg_locked': q2.get('price')}
